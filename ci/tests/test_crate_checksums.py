"""The build lets cargo compile the vendored crates that our patches change.

cargo refuses a vendored crate whose files differ from `.cargo-checksum.json`.
zz-webgpu-geometry-per-profile.patch carried that one-line file, so the first
wgpu update after it (Firefox 163.0b8) rejected the patch.
"""

import json

import pytest

from ci._util import BROWSER_ROOT


@pytest.fixture
def patch_py(load_patch_py):
    return load_patch_py()


def test_only_the_crates_a_patch_changes_lose_their_checksums(tmp_path, monkeypatch, patch_py):
    for crate in ("changed", "other"):
        folder = tmp_path / "third_party" / "rust" / crate
        folder.mkdir(parents=True)
        (folder / ".cargo-checksum.json").write_text('{"files":{"src/lib.rs":"00"},"package":"11"}')
    patch = tmp_path / "a.patch"
    patch.write_text("--- a/third_party/rust/changed/src/lib.rs\n+++ b/third_party/rust/changed/src/lib.rs\n"
                     "@@ -1 +1 @@\n-//! third_party/rust/other/\n+//! b/third_party/rust/other/\n")
    monkeypatch.chdir(tmp_path)
    patch_py.empty_crate_checksums([str(patch)])
    read = {crate: json.loads((tmp_path / "third_party" / "rust" / crate / ".cargo-checksum.json").read_text())
            for crate in ("changed", "other")}
    assert read["changed"] == {"files": {}, "package": "11"}
    assert read["other"] == {"files": {"src/lib.rs": "00"}, "package": "11"}


def test_no_patch_carries_a_checksum_file():
    named = [p.name for p in (BROWSER_ROOT / "patches").rglob("*.patch")
             if ".cargo-checksum.json" in p.read_text(encoding="utf-8", errors="replace")]
    assert named == []
