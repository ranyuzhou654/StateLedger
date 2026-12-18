import hashlib
import itertools

import pytest

from scripts.verify_report import check_hashes, collapse_sets, exact_tail, paired, stale_macro


def test_unsigned_subset_enumeration_matches_direct_randomization():
    values = [-2, 5, 0, -1, 3, 1]
    permutations = list(itertools.product((-1, 1), repeat=len(values)))
    n = sum(abs(sum(a * b for a, b in zip(sign, values))) >= abs(sum(values)) for sign in permutations)
    assert exact_tail(values) == n / len(permutations)
    assert exact_tail([0, 0, 0]) == 1


def test_independent_check_uses_ratio_of_sums_and_skips_empty_draws():
    summary = paired([3, 0, 0], [1, 1, 0], [4, 1, 0], [[0, 0], [1, 1], [2, 2]])
    assert summary["pp"] == "20.000"
    assert (summary["lo"], summary["hi"]) == ("-100.000", "50.000")
    with pytest.raises(ValueError, match="Illegal"):
        paired([2], [1], [1], [[0]])
    with pytest.raises(ValueError, match="nonempty"):
        paired([0], [0], [0], [[0]])


def test_continuation_sets_and_macro_are_not_question_means():
    rows = [dict(group="g", family="existence", probe=str(i), m=str(int(i != 0))) for i in range(6)]
    assert collapse_sets(rows, ["m"], True) == [dict(group="g", m=0)]
    with pytest.raises(ValueError, match="repeated"):
        collapse_sets(rows[:-1] + [rows[0]], ["m"], True)
    rows = [dict(group=str(i), type="T1" if i == 0 else "T2", dimension=dim, m=int(i > 0))
            for i in range(3) for dim in ("A", "B", "C")]
    assert stale_macro(rows, "m")["Overall"] == 50
    with pytest.raises(ValueError, match="Incomplete"):
        stale_macro(rows[1:], "m")


def test_binary_drift_is_detectable_without_a_model(tmp_path):
    data = b"evidence\n"
    (tmp_path / "file.csv").write_bytes(data)
    (tmp_path / "SHA256SUMS").write_text(f"{hashlib.sha256(data).hexdigest()}  file.csv\n")
    check_hashes(tmp_path)
    (tmp_path / "file.csv").write_bytes(b"evidence\r\n")
    with pytest.raises(ValueError, match="checksum"):
        check_hashes(tmp_path)
