"""The shared file toolkit opens every archive type the same way and refuses damaged data."""

import gzip
import zipfile

import pytest

from opendiscourse_research import files


def _zip(path, **contents):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zipped:
        for name, text in contents.items():
            zipped.writestr(name.replace("__", "/").replace("_csv", ".csv").replace("_pdf", ".pdf"), text)
    return path


def test_zip_gzip_and_plain_files_give_the_same_rows(tmp_path):
    text = 'id,name\n01,"Smith, A"\n02,\n'
    plain = tmp_path / "a.csv"
    plain.write_text(text)
    packed = tmp_path / "a.csv.gz"
    packed.write_bytes(gzip.compress(text.encode()))
    zipped = _zip(tmp_path / "a.zip", a_csv=text, notes_pdf="x")
    expected = [{"id": "01", "name": "Smith, A"}, {"id": "02", "name": ""}]
    for path in (plain, packed, zipped):
        (member,) = files.members(path, ".csv")
        assert member.name == "a.csv"
        assert list(files.csv_rows(member)) == expected


def test_a_self_opening_windows_archive_is_read_as_a_zip_and_a_plain_program_is_refused(tmp_path):
    path = _zip(tmp_path / "old.zip", a_csv="id\n7\n")
    path.write_bytes(b"MZ" + b"\0" * 510 + path.read_bytes())
    files.verify(path)
    assert list(files.csv_rows(files.members(path)[0])) == [{"id": "7"}]
    program = tmp_path / "program.zip"
    program.write_bytes(b"MZ" + b"\0" * 510)
    with pytest.raises(files.DamagedFileError, match="not a zip"):
        files.members(program)


def test_a_row_with_the_wrong_number_of_values_is_refused(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("a,b\n1,2\n1,2,3\n")
    with pytest.raises(files.DamagedFileError, match="line 3: 3 values for 2 columns"):
        list(files.csv_rows(files.members(path)[0]))


@pytest.mark.parametrize(("header", "reason"), [("a,,c", "blank"), ("a,b,a", "repeated")])
def test_headers_that_would_lose_values_are_refused(tmp_path, header, reason):
    path = tmp_path / "bad.csv"
    path.write_text(header + "\n1,2,3\n")
    with pytest.raises(files.DamagedFileError, match=reason):
        files.csv_header(files.members(path)[0])


def test_damaged_and_unsafe_archives_are_refused(tmp_path):
    good = _zip(tmp_path / "good.zip", a_csv="a\n" + "123456789\n" * 5000)
    data = bytearray(good.read_bytes())
    data[60] ^= 0xFF
    broken = tmp_path / "broken.zip"
    broken.write_bytes(data)
    files.verify(good)
    with pytest.raises(files.DamagedFileError):
        files.verify(broken)
    short = tmp_path / "short.gz"
    short.write_bytes(gzip.compress(b"abc" * 1000)[:-10])
    with pytest.raises(files.DamagedFileError):
        files.verify(short)
    fake = tmp_path / "page.zip"
    fake.write_text("<html>")
    with pytest.raises(files.DamagedFileError, match="not a zip"):
        files.members(fake)
    unsafe = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(unsafe, "w") as zipped:
        zipped.writestr("../x.csv", "a\n")
    with pytest.raises(files.DamagedFileError, match="unsafe"):
        files.members(unsafe)


def test_a_member_python_cannot_unpack_is_reported_and_never_read_as_data(tmp_path):
    path = _zip(tmp_path / "old.zip", a_csv="id\n7\n", notes_pdf="x" * 100)
    data = bytearray(path.read_bytes())
    local, central = data.rindex(b"PK\x03\x04"), data.rindex(b"PK\x01\x02")
    data[local + 8] = data[central + 10] = 9  # Deflate64
    path.write_bytes(data)
    assert files.verify(path) == ["notes.pdf"]
    with pytest.raises(files.UnsupportedCompressionError), files.members(path, ".pdf")[0].open():
        pass


def test_fixed_width_rows_keep_leading_zeros_and_refuse_short_lines(tmp_path):
    path = tmp_path / "f.txt"
    path.write_bytes(b"01ABC 7\r\n02DEF 8\r\n")
    layout = [("state", 1, 2), ("code", 3, 3), ("n", 7, 1)]
    member = files.members(path)[0]
    assert [row["state"] + row["code"] + row["n"] for row in files.fixed_width_rows(member, layout)] == ["01ABC7", "02DEF8"]
    path.write_bytes(b"01A\n")
    with pytest.raises(files.DamagedFileError, match="line 1"):
        list(files.fixed_width_rows(member, layout))


def test_an_ending_matches_in_any_case(tmp_path):
    path = tmp_path / "a.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("CD.csv", "a")
        archive.writestr("notes.TXT", "b")
    assert [m.name for m in files.members(path, "CD.csv")] == ["CD.csv"]
    assert [m.name for m in files.members(path, (".CSV", ".txt"))] == ["CD.csv", "notes.TXT"]
