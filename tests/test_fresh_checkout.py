import json

from scripts import check_ledgerdial_splits as splits


def test_initial_split_check_creates_the_results_tree(monkeypatch, tmp_path):
    # Use the shipped inputs and an empty output root.
    monkeypatch.setattr(splits, "ROOT", tmp_path)
    splits.main()
    result = json.loads((tmp_path / "results/final_analysis/splits.json").read_text())
    assert result["replication"]["probes"] == 784
    assert result["test"]["dialogues"] == 60
