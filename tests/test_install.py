import pytest

from scripts.check_install import check_resources


def test_distribution_preserves_prompt_bytes(tmp_path):
    original, installed = tmp_path / "original", tmp_path / "installed"
    original.mkdir()
    installed.mkdir()
    (original / "prompt.txt").write_bytes(b"prompt\n")
    with pytest.raises(ValueError, match="Missing"):
        check_resources(original, installed)
    (installed / "prompt.txt").write_bytes(b"prompt\r\n")
    with pytest.raises(ValueError, match="Changed"):
        check_resources(original, installed)
    (installed / "prompt.txt").write_bytes(b"prompt\n")
    assert check_resources(original, installed) == 1
