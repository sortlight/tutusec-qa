import io
import stat
import struct
import zipfile

import pytest
from conftest import SAMPLES, make_zip, zip_dir

from tutusec.uploads import UploadError, detect, extract, inspect_archive


@pytest.mark.parametrize("name", ["../evil.txt", "a/../../evil.txt", "/etc/passwd", "C:/evil.txt", "a\\..\\evil.txt"])
def test_escaping_paths_are_refused(archive, name):
    with pytest.raises(UploadError, match="escapes|unsafe"):
        inspect_archive(archive({name: "x"}))


def test_symlink_is_refused(archive):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        link = zipfile.ZipInfo("link")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        z.writestr(link, "/etc/passwd")
    with pytest.raises(UploadError, match="link or special file"):
        inspect_archive(archive(buf.getvalue()))


def test_zip_bomb_is_refused(archive):
    with pytest.raises(UploadError, match="compression ratio"):
        inspect_archive(archive({"zeros.bin": b"\0" * 12_000_000}))


def test_false_size_in_the_header_cannot_unpack_more(archive, tmp_path):
    """The declared size is attacker controlled, so a lie must end in an error and not in a full disk."""
    import os
    raw = bytearray(make_zip({"a.bin": os.urandom(5000)}))
    central = raw.rfind(b"PK\x01\x02")
    raw[central + 24:central + 28] = (10).to_bytes(4, "little")
    with pytest.raises(UploadError):
        extract(archive(bytes(raw)), tmp_path / "out")
    assert sum(f.stat().st_size for f in (tmp_path / "out").rglob("*") if f.is_file()) <= 5000


def test_duplicate_paths_are_refused(archive):
    with pytest.raises(UploadError, match="same path twice"):
        inspect_archive(archive({"App.js": "1", "app.js": "2"}))


def test_encrypted_entry_is_refused(archive):
    raw = bytearray(make_zip({"a.txt": "hello"}))
    raw[raw.rfind(b"PK\x01\x02") + 8] |= 1
    with pytest.raises(UploadError, match="password"):
        inspect_archive(archive(bytes(raw)))


def test_too_many_files_and_empty_archives(archive):
    with pytest.raises(UploadError, match="more than 200"):
        inspect_archive(archive({f"f{i}.txt": "x" for i in range(201)}))
    with pytest.raises(UploadError, match="no files to assess"):
        inspect_archive(archive({"node_modules/a/index.js": "x"}))


def test_not_an_archive(archive):
    with pytest.raises(UploadError, match="do not match"):
        detect(archive(b"MZ this is a program"), "a.zip")
    with pytest.raises(UploadError, match="damaged"):
        detect(archive(b"PK\x03\x04 broken"), "a.zip")


def test_extract_is_private_and_drops_scanner_controls(archive, tmp_path):
    out = tmp_path / "out"
    extract(archive({"proj/src/a.js": "1", "proj/.semgrepignore": "*", "proj/node_modules/x/y.js": "1"}), out)
    assert [str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()] == ["src/a.js"]
    assert stat.S_IMODE((out / "src/a.js").stat().st_mode) == 0o600


def test_detects_the_sample(archive):
    d = detect(archive(zip_dir(SAMPLES / "demo-shop")), "demo-shop.zip")
    assert d["type"] == "Web application" and {"React", "Express", "Docker"} <= set(d["technologies"])
    assert d["site_root"] == "dist" and d["lockfiles"] == ["package-lock.json"] and d["api_specs"] == ["openapi.yaml"]
    assert set(d["categories"]) == {"security", "source", "dependencies", "configuration", "api", "functional", "accessibility"}


def test_only_applicable_tests_are_offered(archive):
    d = detect(archive({"main.py": "print(1)"}), "a.zip")
    assert set(d["categories"]) == {"security", "source", "configuration"} and len(d["notes"]) == 2


def test_mobile_packages(archive):
    apk = {"AndroidManifest.xml": "x", "classes.dex": "x"}
    assert detect(archive(apk), "a.apk")["kind"] == "android"
    assert detect(archive({"Payload/App.app/Info.plist": "x"}), "a.ipa")["kind"] == "ios"
    with pytest.raises(UploadError, match="Android package"):
        detect(archive({"a.txt": "x"}), "a.apk")
    with pytest.raises(UploadError, match="iOS package"):
        detect(archive(apk), "a.ipa")
    with pytest.raises(UploadError, match="Rename it to .apk"):
        detect(archive(apk), "a.zip")


def test_a_huge_file_list_is_refused_before_it_is_loaded(archive, monkeypatch):
    n = 60_000  # above 200 entries * 8 * 200 bytes
    entry = struct.pack("<4s4B4HL2L5H2L", b"PK\x01\x02", 20, 3, 20, 0, 0, 0, 0, 33, 0, 0, 0, 8, 0, 0, 0, 0, 0, 0)
    listing = b"".join(entry + b"a%07d" % i for i in range(n))
    end = struct.pack("<4s4H2LH", b"PK\x05\x06", 0, 0, n, n, len(listing), 30, 0)
    p = archive(b"PK\x03\x04" + b"\0" * 26 + listing + end)
    monkeypatch.setattr(zipfile, "ZipFile", lambda *_: pytest.fail("the archive was opened"))
    with pytest.raises(UploadError, match="too many files"):
        inspect_archive(p)
