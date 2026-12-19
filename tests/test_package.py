import zipfile

import pytest

from scripts.package_release import package, sha, validate


def test_release_has_deterministic_bytes_and_matching_digests(tmp_path):
    files = {"b": b"other", "folder/a": "研究".encode()}
    dest = tmp_path / "example.zip"
    package(dest, files)
    original = dest.read_bytes()
    package(dest, dict(reversed(list(files.items()))))
    assert dest.read_bytes() == original
    with zipfile.ZipFile(dest) as archive:
        entries = archive.read("example/SHA256SUMS").decode().splitlines()
        assert len(entries) == 2
        for line in entries:
            digest, path = line.split("  ", 1)
            assert digest == sha(archive.read("example/" + path))


def test_package_rejects_private_files_and_unsafe_paths():
    for name in (".env", "data/raw/corpus", "external/model", "../private", ".cache/model", "a/b.log",
                 "/private/text", r"foo\bar", "docs/proposal/x", ".DS_Store", "result.key"):
        with pytest.raises(ValueError, match="name"):
            validate(name, b"")
    validate(".env.example", b"EXAMPLE_API_KEY=")
    with pytest.raises(ValueError, match="contents"):
        validate("sample.py", b"sk-" + b"0"*32)
    with pytest.raises(ValueError, match="contents"):
        validate("results/test.json", b'{"api_key": "x"}')


def test_included_wheel_must_match_code_and_prompt_files():
    import io
    from scripts.package_release import check_wheel

    def build(items):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as wheel:
            for path, data in items.items():
                wheel.writestr(path, data)
        return buffer.getvalue()

    src = {"stateledger/api.py": b"pass", "prompts/test.txt": b"prompt"}
    wheel = {"stateledger/api.py": b"pass", "stateledger/prompts/test.txt": b"prompt",
             "stateledger-0.0.1.dist-info/METADATA": b"Name: stateledger"}
    check_wheel(build(wheel), src)
    with pytest.raises(ValueError, match="disagree"):
        check_wheel(build(wheel), {**src, "prompts/test.txt": b"old"})
    with pytest.raises(ValueError, match="Unexpected"):
        check_wheel(build({**wheel, "stateledger/other.dat": b"extra"}), src)
    with pytest.raises(ValueError, match="Incomplete"):
        check_wheel(build(wheel), {**src, "stateledger/other.py": b"pass"})
