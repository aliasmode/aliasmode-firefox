#!/usr/bin/env python3
"""Build the AliasMode font packs: one zip of fonts per OS family.

The engine packages carry no fonts of other OSes. A profile whose identity is
another OS needs that OS's fonts, so the app downloads its pack once, checks it
against the SHA-256 it pins, unpacks it in its own data folder and passes the
folder to the engine (config key aliasmode:fontsDir, font-pack-dir.patch).

The Windows and macOS packs hold the font files of that OS, copied from it. The
Linux pack holds the OS's set of the 152.0.4-beta.30 r4 packages, which are the
fonts the app's font lists were made for: bundle/fonts/linux/ at SOURCE_REF.
A pack is flat, because DirectWrite and CoreText activate one flat directory.
Names are unique within a set (checked here). The zip is reproducible: entries
are sorted, with a fixed date and mode, so the same source gives the same pack.
Each OS has its own revision, which rises when its pack changes.

Windows, revision 3: every TrueType file a current Windows 11 installs
(--windows, C:\\Windows\\Fonts of a windows-11-arm runner; font files are the same
for every processor). Most files of the r4 set are those of Windows Server 2022
(another Segoe UI Emoji, Candara, Consolas), and it has no Cascadia Code,
Cascadia Mono, Sans Serif Collection or SimSun-ExtG, which Windows 11 24H2 has.

Windows, revision 3: Firefox's own emoji font, which the Linux set has already.
Firefox has it in its package on those systems and not on macOS, where a page of a
Windows identity missed the family "Twemoji Mozilla".

macOS, revision 3: every font file a macOS 15 installs (--macos,
/System/Library/Fonts of a macos-15-intel runner). Many files of the r4 set were
those of an older macOS (another San Francisco, New York, Kohinoor Bangla, Mukta
Mahee), and its emoji were a reduced copy of Apple's: 256 colours in one size, so no
Mac drew them.
Four files are not as they are on the Mac:
- AppleColorEmoji.ttf is the first face of Apple Color Emoji.ttc, with a picture
  for each emoji that macOS mirrors by itself (with_mirrored_pictures).
- PingFang.ttc is still of the r4 set. It gets the characters and widths of
  PingFangUI.ttc, the file of macOS 15, whose outlines only macOS can draw
  (with_new_pingfang).
- NISC18030.ttf (GB18030 Bitmap) has the sizes of its letters, but not their pictures,
  which stand in tables that only Core Text reads (with_sizes_only).
- DecoTypeNastaleeqUrdu.ttc (33 MB) has only the character that a Mac takes it for
  (with_one_character).
A face whose only full-Unicode cmap is a Unicode-platform format 12 subtable
(Geneva, Apple Symbols, Big Caslon, STHeiti) gets a (3,10) copy of it. Firefox
reads that subtable only on macOS (gfxFontUtils.cpp, FindPreferredSubtable), so
on Linux and Windows those faces mapped no character and measured as not
installed. The mapping itself is unchanged. And some composed letters (ầ of Times, ç of
Times New Roman) get another box or other places for their parts, because only Core Text
drew them at their place (for_every_system).

Beside the fonts the macOS pack has two tables, measured on that macOS:
- mac-fonts.tsv: which font a Mac takes for a name, a style and a character.
  AliasMode Chromium finds the fonts of the pack with it
  (skia/ext/mac_font_collection.h there). Its `file` lines name every font file
  that it uses.
- mac-names.tsv: for Firefox (zzz-identity-font-names.patch), one line for each font
  in the order of the files, with tabs between: the PostScript name, the weight, the
  width in percent and 1 for italic on a Mac (0 0 0: those of the file), 1 for one
  width, the file, the number in it, the number of family names, those names (the one
  of macOS first), and the names under which src: local() finds the font there.

    python3 scripts/package-font-packs.py --out dist \
        --macos <folder of /System/Library/Fonts and PingFangUI.ttc> --macos-source "<macOS version>" \
        --windows <folder of C:\\Windows\\Fonts> --windows-source "<Windows version>"
"""

import argparse
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

from fontTools import subset
from fontTools.fontBuilder import FontBuilder
from fontTools.ttLib import TTCollection, TTFont, newTable
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.ttLib.tables.DefaultTable import DefaultTable
from fontTools.varLib.models import normalizeLocation, piecewiseLinearMap
from fontTools.varLib.varStore import VarStoreInstancer
from PIL import Image, ImageOps

from package import ascii_file_names

# aliasmode-runtime-152.0.4-beta.30-r4: the last tree that kept the fonts in git.
SOURCE_REF = 'ab1519b7caef2c32c83c59f5028745ae71bb9478'
PACK_REVISIONS = {'windows': '3', 'macos': '3', 'linux': '2'}
MACOS_TABLES = [os.path.join(os.path.dirname(os.path.abspath(__file__)), name) for name in ('mac-fonts.tsv', 'mac-names.tsv')]
TWEMOJI = ('https://raw.githubusercontent.com/mozilla-firefox/firefox/FIREFOX_159_0_RELEASE/browser/fonts/TwemojiMozilla.ttf',
           '6d90152ee0d29e82fe2a87793af5aa4b7ad13e6538360889e141e81ed299ee8e')


def git(*args, **kwargs):
    return subprocess.run(['git', *args], check=True, **kwargs)


def ensure_commit(ref):
    """CI checks out one commit only; fetch the source commit when it is missing."""
    present = subprocess.run(['git', 'cat-file', '-e', f'{ref}^{{commit}}'],
                             capture_output=True).returncode == 0
    if not present:
        git('fetch', '--depth', '1', 'origin', ref)


def font_files(ref, os_name):
    """(basename, bytes) for every file under bundle/fonts/<os>/ at ref, sorted by name."""
    # From the top level: run in browser/, git archive takes paths below browser/ only.
    top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], check=True, capture_output=True, text=True).stdout.strip()
    archive = subprocess.Popen(['git', '-C', top, 'archive', '--format=tar', ref, f'bundle/fonts/{os_name}'],
                               stdout=subprocess.PIPE)
    files = {}
    with tarfile.open(fileobj=archive.stdout, mode='r|') as tar:
        for member in tar:
            if not member.isfile():
                continue
            name = os.path.basename(member.name)
            if name in files:
                raise SystemExit(f'{os_name}: two files are named {name}; a flat pack needs unique names')
            files[name] = tar.extractfile(member).read()
    if archive.wait() != 0:
        raise SystemExit(f'git archive failed for bundle/fonts/{os_name} at {ref}')
    if not files:
        raise SystemExit(f'{os_name}: no fonts under bundle/fonts/{os_name} at {ref}')
    return sorted(files.items())


def mac_files(directory):
    """{basename: bytes} for every file of a Mac's own fonts, under the ASCII names the app's unzip needs."""
    if not os.path.isdir(directory) or 'SFNS.ttf' not in os.listdir(directory):
        raise SystemExit(f'--macos {directory!r} does not hold the fonts of a macOS 15')
    with tempfile.TemporaryDirectory() as temp:
        for name in os.listdir(directory):
            shutil.copyfile(os.path.join(directory, name), os.path.join(temp, name))
        ascii_file_names(temp)
        files = {}
        for name in sorted(os.listdir(temp)):
            with open(os.path.join(temp, name), 'rb') as fh:
                files[name] = fh.read()
    return files


def readable_off_mac(cmap):
    """Whether Firefox on Linux or Windows finds a cmap subtable it reads (FindPreferredSubtable)."""
    for t in cmap.tables:
        p, e, f = t.platformID, t.platEncID, t.format
        if (p == 3 and e == 0) or (f == 4 and (p == 0 or (p == 3 and e == 1))) \
                or (f in (10, 12) and p == 3 and e == 10) or (f == 13 and p in (0, 3)):
            return True
    return False


def for_every_system(data):
    """A font file of a Mac as systems without Core Text need it; `data` itself when nothing changes."""
    def add_cmap(face):
        """A (3,10) copy of a Unicode-platform format 12 cmap that only macOS Firefox could read."""
        if 'cmap' not in face or readable_off_mac(face['cmap']):
            return False
        unicode12 = next((t for t in face['cmap'].tables
                          if t.platformID == 0 and t.format == 12 and t.platEncID not in (5, 6)), None)
        if unicode12 is None:
            return False
        copy = CmapSubtable.newSubtable(12)
        copy.platformID, copy.platEncID, copy.language, copy.cmap = 3, 10, 0, dict(unicode12.cmap)
        face['cmap'].tables.append(copy)
        face['cmap'].tables.sort(key=lambda t: (t.platformID, t.platEncID, t.language))
        return True

    def place_letters(face):
        """A composed letter stands where it is drawn. FreeType, Fontations and DirectWrite move it so that
        the box of its outline begins at its side bearing. Core Text does so with each simple part and not
        with the whole. For some letters that is another place (a fifth of the size for the ầ of Times, a
        hair for the ç of Times New Roman). There the parts and the box move, and not the side bearing:
        Firefox measures a letter from it on every system."""
        if 'glyf' not in face:
            return False
        outlines, places, metrics = bytearray(face.reader['glyf']), face['loca'].locations, face['hmtx'].metrics
        names = face.getGlyphOrder()
        starts = {name: start for name, start, end in zip(names, places, places[1:]) if start != end}

        def parts(start):
            at, flags = start + 10, 0x20
            while flags & 0x20:
                flags, part = struct.unpack_from('>HH', outlines, at)
                yield at + 4, flags, names[part]
                at += 4 + (4 if flags & 1 else 2) + (2 if flags & 8 else 4 if flags & 0x40 else 8 if flags & 0x80 else 0)

        def moved(name):
            """How far all but Core Text move a letter: by its own numbers or by those of the part it names."""
            if name not in starts:
                return 0
            contours, left = struct.unpack_from('>2h', outlines, starts[name])
            own = [part for _, flags, part in parts(starts[name]) if flags & 0x200] if contours < 0 else []
            return moved(own[-1]) if own else metrics[name][1] - left

        changed = False
        letters = [(name, start) for name, start in starts.items() if struct.unpack_from('>h', outlines, start)[0] < 0]
        for name, start in letters:
            left, bottom, right = struct.unpack_from('>3h', outlines, start + 2)
            if left != metrics[name][1]:
                struct.pack_into('>3h', outlines, start + 2, metrics[name][1], bottom, right + metrics[name][1] - left)
                changed = True
        for name, start in letters:
            for at, flags, part in parts(start):
                kind, move = '>h' if flags & 1 else '>b', moved(part) - moved(name)
                place = struct.unpack_from(kind, outlines, at)[0] + move
                # A part without flag 2 names points, not a place. The ŉ of Baskerville has one byte, too small.
                if move and flags & 2 and (kind == '>h' or -128 <= place < 128):
                    struct.pack_into(kind, outlines, at, place)
                    changed = True
        if changed:
            face['glyf'] = DefaultTable('glyf')
            face['glyf'].data = bytes(outlines)
        return changed

    if data[:4] not in (b'ttcf', b'\x00\x01\x00\x00', b'true', b'OTTO'):
        return data
    collection = data[:4] == b'ttcf'
    # The head table keeps its date, so the same source gives the same pack.
    font = (TTCollection if collection else TTFont)(io.BytesIO(data), recalcTimestamp=False, recalcBBoxes=False)
    faces = font.fonts if collection else [font]
    if not any([change(face) for face in faces for change in (add_cmap, place_letters)]):
        return data
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def with_mirrored_pictures(data):
    """Apple Color Emoji as every system can draw it: the first face of the file, which is the one of pages.
    For some emoji that look to the right the file has no picture, only a note that they are another one
    mirrored (`flip`). Core Text alone knows that, so here they are pictures too."""
    font = TTCollection(io.BytesIO(data), recalcTimestamp=False).fonts[0]
    for strike in font['sbix'].strikes.values():
        for glyph in strike.glyphs.values():
            if glyph.graphicType == 'flip':
                picture, out = Image.open(io.BytesIO(strike.glyphs[glyph.referenceGlyphName].imageData)), io.BytesIO()
                ImageOps.mirror(picture).save(out, 'PNG', optimize=True)
                glyph.graphicType, glyph.referenceGlyphName, glyph.imageData = 'png ', None, out.getvalue()
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def with_new_pingfang(data, new):
    """PingFang with the characters, the widths and the underline that `new`, the file of a current
    macOS, has. The pack cannot have that file itself: its outlines are in a format of Apple's own
    that only macOS draws. It has each face twice, and the weights of the hidden one (.PingFang) are
    right for both."""
    fonts = TTCollection(io.BytesIO(data), recalcTimestamp=False, recalcBBoxes=False)
    instances = {face['name'].getDebugName(instance.postscriptNameID): (face, instance.coordinates)
                 for face in TTCollection(io.BytesIO(new), lazy=True) for instance in face['fvar'].instances}
    for font in fonts:
        name = font['name'].getDebugName(6)
        face, place = instances['.' + name.lstrip('.')]
        axes = face['fvar'].axes
        place = normalizeLocation(place, {a.axisTag: (a.minValue, a.defaultValue, a.maxValue) for a in axes})
        place = {tag: piecewiseLinearMap(at, face['avar'].segments[tag]) for tag, at in place.items()}
        variations = face['HVAR'].table
        delta = VarStoreInstancer(variations.VarStore, axes, place)
        numbers = (variations.AdvWidthMap.mapping if variations.AdvWidthMap else face.getReverseGlyphMap())
        characters = next(t.cmap for t in face['cmap'].tables if t.isUnicode() and t.format == 12)
        metrics = font['hmtx'].metrics
        for character, glyph in font.getBestCmap().items():
            if character in characters:
                there = characters[character]
                width = face['hmtx'][there][0] + delta[numbers[there]]
                metrics[glyph] = (round(width), metrics[glyph][1])
        for table in font['cmap'].tables:
            if table.format != 14:
                table.cmap = {c: glyph for c, glyph in table.cmap.items() if c in characters}
        # A text field is as wide as the widest letter and the average width allow.
        font['hhea'].advanceWidthMax = face['hhea'].advanceWidthMax
        font['OS/2'].xAvgCharWidth = face['OS/2'].xAvgCharWidth
        for number in ('underlinePosition', 'underlineThickness'):
            setattr(font['post'], number, getattr(face['post'], number))
        if name.startswith('.'):
            for number in ('ascent', 'descent', 'lineGap'):
                setattr(font['hhea'], number, getattr(face['hhea'], number))
        # Core Text and HarfBuzz use the tracking (`trak`) of fonts with a `STAT` table only.
        font['STAT'] = newTable('STAT')
        font['STAT'].table = stat = otTables.STAT()
        stat.Version, stat.DesignAxisRecord, stat.AxisValueArray, stat.ElidedFallbackNameID = 0x00010001, None, None, 2
    out = io.BytesIO()
    fonts.save(out)
    # The faces for Macau, which macOS 15 has too, are those for Hong Kong.
    fonts, more = (TTCollection(io.BytesIO(out.getvalue()), lazy=True, recalcTimestamp=False, recalcBBoxes=False) for _ in range(2))
    for font in more:
        if font['name'].getDebugName(6).startswith('PingFangHK'):
            for record in font['name'].names:
                record.string = record.toUnicode().replace('PingFang HK', 'PingFang MO').replace('PingFangHK', 'PingFangMO')
            fonts.fonts.append(font)
    out = io.BytesIO()
    fonts.save(out)
    return out.getvalue()


def with_sizes_only(data):
    """A font of pictures alone, in Apple's tables for them, as every system can load it: with the widths and the
    height of its letters, and without a shape."""
    font = TTFont(io.BytesIO(data), recalcTimestamp=False)
    for tag, theirs in (('head', 'bhed'), ('EBLC', 'bloc')):
        font[tag] = newTable(tag)
        font[tag].decompile(font.reader[theirs], font)
    font['head'].magicNumber = 0x5F0F3CF5
    strike = font['EBLC'].strikes[0]
    line, pixel = strike.bitmapSizeTable.hori, font['head'].unitsPerEm // strike.bitmapSizeTable.ppemY
    widths = {name: (table.metrics.horiAdvance * pixel, 0) for table in strike.indexSubTables for name in table.names}
    for tag in ('bhed', 'bloc', 'bdat', 'EBLC'):
        del font[tag]
    builder = FontBuilder(font=font)
    builder.isTTF = True
    builder.setupGlyf({name: Glyph() for name in font.getGlyphOrder()})
    builder.setupHorizontalMetrics({name: widths.get(name, (0, 0)) for name in font.getGlyphOrder()})
    builder.setupHorizontalHeader(ascent=line.ascender * pixel, descent=line.descender * pixel)
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def with_one_character(data, character):
    """A font file cut down to one character, for fonts that a Mac hides and takes for nothing else."""
    font = TTCollection(io.BytesIO(data), recalcTimestamp=False)
    for face in font.fonts:
        cutter = subset.Subsetter(subset.Options(layout_features=[], name_IDs=['*'], notdef_outline=True))
        cutter.populate(unicodes=[character])
        cutter.subset(face)
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def macos_files(ref, directory):
    files = mac_files(directory)
    old = dict(font_files(ref, 'macos'))
    files['AppleColorEmoji.ttf'] = with_mirrored_pictures(files.pop('Apple Color Emoji.ttc'))
    files['PingFang.ttc'] = with_new_pingfang(old['PingFang.ttc'], files.pop('PingFangUI.ttc'))
    files['NISC18030.ttf'] = with_sizes_only(files['NISC18030.ttf'])
    files['DecoTypeNastaleeqUrdu.ttc'] = with_one_character(files['DecoTypeNastaleeqUrdu.ttc'], 0x061D)
    for name, data in files.items():
        files[name] = for_every_system(data)
        if files[name] is not data:
            print(f'macos: {name}: changed for every system')
    tables = {}
    for path in MACOS_TABLES:
        with open(path, 'rb') as fh:
            tables[os.path.basename(path)] = fh.read()
    used = {line.split('\t')[1] for line in tables['mac-fonts.tsv'].decode().splitlines() if line.startswith('file\t')}
    if used - set(files):
        raise SystemExit(f'macos: mac-fonts.tsv names fonts that the pack lacks: {sorted(used - set(files))}')
    files.update(tables)
    return sorted(files.items())


def windows_files(directory):
    """(basename, bytes) for every TrueType file of a Windows' own fonts folder (its .fon bitmap
    fonts are not for DirectWrite). The names are lower case: Windows writes one name in many ways."""
    files = {}
    for name in os.listdir(directory):
        if name.lower().endswith(('.ttf', '.ttc', '.otf')):
            with open(os.path.join(directory, name), 'rb') as fh:
                files[name.lower()] = fh.read()
    if 'segoeui.ttf' not in files or 'cascadiamono.ttf' not in files:
        raise SystemExit(f'--windows {directory!r} is not the fonts folder of a Windows 11')
    return sorted(files.items())


def with_twemoji(files):
    url, digest = TWEMOJI
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f'{url} is not the file this pack was made with')
    return sorted([*files, (url.rsplit('/', 1)[1], data)])


def write_pack(path, files):
    # The app counts the files after it unpacked them: one name twice makes the pack useless.
    if len(dict(files)) != len(files):
        raise SystemExit(f'{path}: two files have the same name')
    with zipfile.ZipFile(path, 'w') as pack:
        for name, data in files:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            pack.writestr(info, data, compresslevel=9)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--ref', default=SOURCE_REF, help='commit whose bundle/fonts/<os>/ is used')
    parser.add_argument('--out', default='dist', help='output directory')
    parser.add_argument('--macos', required=True,
                        help="a macOS 15's /System/Library/Fonts with the PingFangUI.ttc of its FontServices.framework")
    parser.add_argument('--macos-source', required=True,
                        help='the macOS release the files were copied from, recorded in the manifest')
    parser.add_argument('--windows', required=True, help="a Windows 11's C:\\Windows\\Fonts")
    parser.add_argument('--windows-source', required=True,
                        help='the Windows release the files were copied from, recorded in the manifest')
    args = parser.parse_args()

    ensure_commit(args.ref)
    os.makedirs(args.out, exist_ok=True)
    manifest = {'sourceRef': args.ref, 'revision': max(PACK_REVISIONS.values()),
                'macosSource': args.macos_source, 'windowsSource': args.windows_source, 'packs': {}}
    for os_name, revision in PACK_REVISIONS.items():
        files = (macos_files(args.ref, args.macos) if os_name == 'macos'
                 else with_twemoji(windows_files(args.windows)) if os_name == 'windows' else font_files(args.ref, os_name))
        name = f'aliasmode-fonts-{os_name}-{revision}.zip'
        path = os.path.join(args.out, name)
        write_pack(path, files)
        manifest['packs'][os_name] = {
            'asset': name,
            'size': os.path.getsize(path),
            'sha256': sha256(path),
            'files': len(files),
            'unpackedBytes': sum(len(data) for _, data in files),
        }
        print(f"{manifest['packs'][os_name]['sha256']}  {name}  "
              f"({len(files)} files, {manifest['packs'][os_name]['size']} bytes)")
        sys.stdout.flush()
    with open(os.path.join(args.out, f"aliasmode-fonts-{manifest['revision']}.json"), 'w') as fh:
        json.dump(manifest, fh, indent=1)
        fh.write('\n')


if __name__ == '__main__':
    main()
