"""Protect the correspondence between the two layouts and the published observations."""
from xml.etree import ElementTree

from scripts.build_readme_figures import EVIDENCE, OUT, METHODS, methods, retention
from scripts.report_inputs import grouped
from scripts.verify_report import read_csv


def test_readme_figures_match_the_evidence_in_both_layouts():
    counts = read_csv(EVIDENCE / "replication-counts.csv")
    totals = grouped(counts, [])["methods"]
    events = read_csv(EVIDENCE / "replication-retention.csv")
    matched = [r for r in events if r["stateledger_before"] == r["llm_free_before"] == "1"]
    for mobile, suffix in ((False, ""), (True, "-mobile")):
        chart = retention(events, totals, mobile)
        assert (OUT / f"retention{suffix}.svg").read_bytes() == chart.encode()
        # Every event has one mark for each writer, plus one legend entry per symbol.
        marks = [el.get("href") for el in ElementTree.fromstring(chart).findall("{*}use")][2:]
        expected = ["#kept" if r[method+"_after"] == "1" else "#lost"
                    for method in ("stateledger", "llm_free")
                    for kind in ("historical", "hypothetical", "third_party")
                    for r in matched if r["kind"] == kind]
        assert marks == expected
        overview = methods(totals, mobile)
        assert (OUT / f"methods{suffix}.svg").read_bytes() == overview.encode()
        cells = [el.text for el in ElementTree.fromstring(overview).findall("{*}text")][4:]
        assert cells[::4] == list(METHODS.values())
        for i, method in enumerate(METHODS):
            m = totals[method]["metrics"]
            assert cells[4*i+1:4*i+3] == [f"{m[key]['pct']:.1f}%" for key in ("overall", "smr")]
            assert cells[4*i+3] == f"{totals[method]['totals']['write_calls']:,}"
