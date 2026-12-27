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
/System/Library/Fonts of a macos-15-intel runner), without two large ones: Apple
Color Emoji (188 MB) and DecoType Nastaleeq Urdu (33 MB, used for one character).
Many files of the r4 set were those of an older macOS (another San Francisco, New
York, Kohinoor Bangla, Mukta Mahee). Two files are still of that set:
- AppleColorEmoji.ttf, a conversion of Apple's pictures to a format that all
  engines draw. It gets the numbers that macOS has (with_core_text_numbers).
- PingFang.ttc. It gets the characters and widths of PingFangUI.ttc, the file of
  macOS 15, whose outlines only macOS can draw (with_new_pingfang).
A face whose only full-Unicode cmap is a Unicode-platform format 12 subtable
(Geneva, Apple Symbols, Big Caslon, STHeiti) gets a (3,10) copy of it. Firefox
reads that subtable only on macOS (gfxFontUtils.cpp, FindPreferredSubtable), so
on Linux and Windows those faces mapped no character and measured as not
installed. The mapping itself is unchanged.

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
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

from fontTools.ttLib import TTCollection, TTFont, newTable
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.varLib.models import normalizeLocation, piecewiseLinearMap
from fontTools.varLib.varStore import VarStoreInstancer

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


def with_windows_ucs4_cmap(data):
    """The face with a (3,10) copy of its Unicode-platform format 12 cmap when only macOS Firefox
    could read it, else `data` unchanged."""
    def add(face):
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

    if data[:4] not in (b'ttcf', b'\x00\x01\x00\x00', b'true', b'OTTO'):
        return data
    collection = data[:4] == b'ttcf'
    # The head table keeps its date, so the same source gives the same pack.
    font = (TTCollection(io.BytesIO(data), recalcTimestamp=False) if collection
            else TTFont(io.BytesIO(data), recalcTimestamp=False))
    if not any([add(face) for face in (font.fonts if collection else [font])]):
        return data
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def with_core_text_numbers(data):
    """Apple Color Emoji with the numbers that macOS has for it, measured in stock Chrome and Firefox:
    800 units, every glyph one em wide, ascent 1 em, descent 5/16 em. The file is a conversion with
    the numbers of Noto Color Emoji."""
    font = TTFont(io.BytesIO(data), recalcTimestamp=False)
    em, descent = 800, 250
    head, os2 = font['head'], font['OS/2']
    head.unitsPerEm = em
    # The pictures are up to 1.25 em wide, below 16 px.
    head.xMin, head.yMin, head.xMax, head.yMax = 0, -descent, em * 5 // 4, em
    for table in (font['hhea'], font['vhea']):
        table.lineGap = 0
    font['hhea'].ascent, font['hhea'].descent, font['hhea'].advanceWidthMax = em, -descent, em
    font['vhea'].ascent, font['vhea'].descent, font['vhea'].advanceHeightMax = em // 2, -em // 2, em
    os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap = em, -descent, 0
    os2.usWinAscent, os2.usWinDescent = em, descent
    os2.sxHeight, os2.sCapHeight, os2.xAvgCharWidth = em * 5 // 8, em, em
    post = font['post']
    post.underlinePosition, post.underlineThickness = -em * 5 // 32, em // 16
    for table in (font['hmtx'], font['vmtx']):
        table.metrics = {glyph: (em if advance else 0, 0) for glyph, (advance, _) in table.metrics.items()}
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def with_new_pingfang(data, new):
    """PingFang with the characters and the widths that `new`, the file of a current macOS, has. The
    pack cannot have that file itself: its outlines are in a format of Apple's own that only macOS
    draws. It has each face twice, and the weights of the hidden one (.PingFang) are right for both."""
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
        # Firefox makes a text field as wide as the widest letter allows.
        font['hhea'].advanceWidthMax = face['hhea'].advanceWidthMax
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


def macos_files(ref, directory):
    files = mac_files(directory)
    old = dict(font_files(ref, 'macos'))
    files['AppleColorEmoji.ttf'] = with_core_text_numbers(old['AppleColorEmoji.ttf'])
    files['PingFang.ttc'] = with_new_pingfang(old['PingFang.ttc'], files.pop('PingFangUI.ttc'))
    for name, data in files.items():
        files[name] = with_windows_ucs4_cmap(data)
        if files[name] is not data:
            print(f'macos: {name}: added a (3,10) cmap')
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
