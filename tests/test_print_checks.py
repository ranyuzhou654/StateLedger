import csv
import json

import pytest

from scripts.check_print import check_languages, check_report_pages


def test_language_check_keeps_pages_and_decimal_multiplicities():
    check_languages(["down 4.2, 4.2", "1.0"], ["−4.2，4.2", "+1.0"])
    for other in (["4.2", "1.0"], ["1.0", "4.2, 4.2"], ["4.2, 4.3", "1.0"]):
        with pytest.raises(ValueError, match="page 1"):
            check_languages(["4.2, 4.2", "1.0"], other)


def test_report_anchors_must_occur_on_the_expected_page(tmp_path):
    for split in ("test", "replication"):
        with (tmp_path / f"{split}-contrasts.csv").open("w") as file:
            table = csv.writer(file)
            table.writerow("left right metric a b den pp lo hi".split())
            table.writerow("stateledger llm_free fir 2 4 1000 -0.2 -0.405 0".split())
    for tag in ("contrast", "stale", "lme", "wording"):
        d = {k: {"methods": {"m": dict(num=17, den=99, pct=17.172)}}
             for k in ("all", "pairs", "existence", "current", "ever")}
        d["official"] = {"m": {"Overall": 17.2}}
        (tmp_path / f"{tag}-scores.json").write_text(json.dumps(d))
    named = {"test": {"totals": {"names_only": dict(ok=11, n=14, stale_bad=1, stale_n=5)}}}
    (tmp_path / "named-answers.json").write_text(json.dumps(named))
    texts = ["17/99 17.2"]*36
    texts[35] = "11/14 and 1/5"
    texts[8] = "2/1,000 4/1,000 −0.20 [−0.41, 0.00]"
    check_report_pages(texts, tmp_path)
    texts[17] = "18/99 17.2"
    with pytest.raises(ValueError, match="page 18"):
        check_report_pages(texts, tmp_path)
