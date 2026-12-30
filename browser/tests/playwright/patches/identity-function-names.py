"""
A media error names a C++ function as the compiler of the claimed system writes it.

MediaError.message holds the name of the function that gave up on a file. What is
"static T mozilla::A::B()" on Linux and macOS is "static T __cdecl mozilla::A::B(void)"
on Windows, so one damaged file told a page the system the browser was built for
(zzz-identity-function-names.patch).

EXPECTED: stock Firefox 163.0b7 on Linux, on Windows Server 2025 and on macOS 26.
What PASS means: an identity of each OS names both functions as that OS does.

    python browser/tests/playwright/patches/identity-function-names.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

ORIGIN = "https://camoufox.test/"
# The page's own script loads a text that says it is a film and a film without a track:
# the message for a script of another principal is only "Failed to open media".
PAGE = """<!doctype html><script>
  const text = (s) => [...s].map((c) => c.charCodeAt(0));
  const box = (kind, body) => [0, 0, 0, body.length + 8, ...text(kind), ...body];
  const files = [text("no film ".repeat(20)),
    [...box("ftyp", [...text("isom"), 0, 0, 2, 0, ...text("isommp41")]), ...box("moov", box("mvhd", Array(100).fill(0)))]];
  Promise.all(files.map((bytes) => new Promise((done) => {
    const video = document.createElement("video");
    video.onerror = () => done(video.error.message);
    video.src = URL.createObjectURL(new Blob([new Uint8Array(bytes)], {type: "video/mp4"}));
  }))).then((messages) => { document.title = JSON.stringify(messages); });
</script>"""

ERROR = "NS_ERROR_DOM_MEDIA_METADATA_ERR (0x806e0006) - "
HERE = [
    ERROR + "static MP4Metadata::ResultAndByteBuffer mozilla::MP4Metadata::Metadata(ByteStream *): Cannot parse metadata",
    ERROR + "virtual RefPtr<MP4Demuxer::InitPromise> mozilla::MP4Demuxer::Init(): Parse MP4 metadata failed",
]
EXPECTED = {
    "linux": HERE,
    "macos": HERE,
    "windows": [name.replace(" mozilla::", " __cdecl mozilla::").replace("()", "(void)") for name in HERE],
}


def main() -> int:
    from camoufox.sync_api import Camoufox

    passed = True
    for os_name, expected in EXPECTED.items():
        with Camoufox(**launch_kwargs(os=os_name)) as browser:
            page = browser.new_page()
            page.route(ORIGIN, lambda route: route.fulfill(content_type="text/html", body=PAGE))
            page.goto(ORIGIN)
            page.wait_for_function("document.title")
            got = json.loads(page.title())
        ok = got == expected
        passed &= ok
        print(f"  {'PASS' if ok else 'FAIL'} an identity of {os_name}: {got}", flush=True)
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
