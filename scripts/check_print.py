"""Check final page geometry, fonts, links and the primary result text with PyMuPDF."""
import argparse
import csv
import json
import re
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/report/evidence"
A1, A4 = (841, 594), (210, 297)


def required_numbers(folder: Path) -> set:
    with (folder / "replication-counts.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    def total(m, field):
        return sum(int(r[field]) for r in rows if r["method"] == m)

    names = ("stateledger", "llm_free")
    n = total(names[0], "n")
    saving = 1 - total(names[0], "write_calls") / total("stateledger_always", "write_calls")
    return {f"{total(names[0], 'ok')}/{n}", f"{saving:.1%}", f"{total(names[0], 'write_calls'):,}",
            *(f"{100*total(m, 'ok')/n:.1f}" for m in names)}


def check_report_pages(texts: list, folder: Path) -> None:
    """Check the printed fractions on their own pages, not just somewhere in the PDF."""
    def check(page, expected):
        text = "".join(texts[page-1].split()).replace("−", "-")
        missing = [s for s in expected if s not in text]
        if missing:
            raise ValueError(f"Report page {page} is missing {missing}")

    for sample in ("test", "replication"):
        with (folder / f"{sample}-contrasts.csv").open() as file:
            for row in csv.DictReader(file):
                if (row["left"], row["right"]) == ("stateledger", "llm_free") and row["metric"] in (
                        "fir", "smr", "mur", "overall", "cfa"):
                    check(9, [f"{int(row[k]):,}/{int(row['den']):,}" for k in ("a", "b")]
                          + [str(Decimal(row[k]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
                             for k in ("pp", "lo", "hi")])
    for tag, page in (("contrast", 15), ("lme", 18), ("stale", 19)):
        scores = json.loads((folder / f"{tag}-scores.json").read_text())
        for endpoint in (("all", "pairs", "existence", "current", "ever") if tag == "contrast" else ("all",)):
            check(page, [f"{r['num']}/{r['den']}" for r in scores[endpoint]["methods"].values()])
        if tag == "stale":
            check(page, [f"{row['Overall']:.1f}" for row in scores["official"].values()])
    scores = json.loads((folder / "wording-scores.json").read_text())
    check(17, [f"{row['pct']:.1f}" for row in scores["all"]["methods"].values()])

    named = json.loads((folder / "named-answers.json").read_text())
    for group in named.values():
        t = group["totals"]["names_only"]
        check(36, [f"{t['ok']}/{t['n']}", f"{t['stale_bad']}/{t['stale_n']}"])


def check_languages(english: list, chinese: list) -> None:
    # One language may use "falls by" where the other uses a signed change.
    def decimals(text):
        return Counter(re.findall(r"\d+\.\d+", text))

    for i, (a, b) in enumerate(zip(english, chinese, strict=True), start=1):
        x, y = decimals(a), decimals(b)
        if x != y:
            raise ValueError(f"Different decimal values on page {i}: {x-y} / {y-x}")


def check_pdf(path: Path, pages: int, size: tuple, numbers: set) -> list:
    import pymupdf

    with pymupdf.open(path) as pdf:
        if pdf.is_encrypted or len(pdf) != pages:
            raise ValueError(f"Unexpected page count or encryption in {path}")
        full_text = ""
        texts = []
        fonts, urls = {}, set()
        for i, page in enumerate(pdf):
            label = f"{path.name} page {i+1}"
            if any(abs(actual-expected*72/25.4) > 1.5 for actual, expected in
                   zip((page.rect.width, page.rect.height), size, strict=True)):
                raise ValueError(f"Wrong dimensions at {label}")
            texts.append(page.get_text())
            text = "".join(texts[-1].split())
            if len(text) < 150 or any(t in text for t in ("??", "�", "\x00", "TODO", "DRAFT", "□")):
                raise ValueError(f"Missing text or unresolved content at {label}")
            full_text += text
            for word in page.get_text("words"):
                if min(word[0], word[1], page.rect.width-word[2], page.rect.height-word[3]) < 4:
                    raise ValueError(f"Inspect text at sheet edge: {label} {word[:5]}")
            fonts.update({f[0]: f[2] for f in page.get_fonts()})
            links = page.get_links()
            for link in links:
                if "uri" in link:
                    if not link["uri"].startswith("https://"):
                        raise ValueError(f"Unexpected external link on {label}")
                    urls.add(link["uri"])
                elif not (0 <= link.get("page", -1) < pages):
                    raise ValueError(f"Unresolved internal link on {label}")
            if pages > 4 and i > 1 and not any(l.get("page") == 1 for l in links):
                raise ValueError(f"No return link to contents at {label}")
        if pages > 4:
            if [item[2] for item in pdf.get_toc()] != list(range(1, pages+1)):
                raise ValueError(f"Missing bookmark or section overflow in {path}")
            if {l.get("page") for l in pdf[1].get_links()} != set(range(1, pages)):
                raise ValueError(f"Incomplete contents links in {path}")
            if len(urls) < 14:
                raise ValueError("Reference links missing")
        for ref, kind in fonts.items():
            if kind == "Type3":
                if pdf.xref_get_key(ref, "CharProcs")[0] not in ("dict", "xref"):
                    raise ValueError(f"Missing embedded Type 3 glyphs in {path}")
            elif not pdf.extract_font(ref)[-1]:
                raise ValueError(f"Missing embedded font in {path}")
        missing = [n for n in numbers if n not in full_text]
        if not fonts or missing:
            raise ValueError(f"Missing font or primary result in {path}: {missing}")
        print(path.name, pages, "pages,", len(fonts), "embedded font subsets,", len(urls), "linked sources")
        return texts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delivery", type=Path, help="Check renamed copies in a delivery folder")
    args = parser.parse_args()
    required = required_numbers(EVIDENCE)
    english = {}
    for tag, suffix in (("", ""), ("-ZH", "_zh")):
        for source, name, pages, size in (
            (f"report/StateLedger-Report{tag}", f"StateLedger-Report{tag}", 38, A4),
            (f"report/StateLedger-Brief{tag}", f"StateLedger-Brief{tag}", 1, A4),
            (f"poster/stateledger{suffix}", f"StateLedger-Poster-A1{tag}", 1, A1),
            (f"poster/stateledger_a4{suffix}", f"StateLedger-Handout-A4{tag}", 4, A4),
        ):
            path = args.delivery / name if args.delivery else ROOT / "docs" / source
            texts = check_pdf(path.with_suffix(".pdf"), pages, size, required)
            if pages > 4:
                check_report_pages(texts, EVIDENCE)
            if tag:
                check_languages(english[name.removesuffix(tag)], texts)
            else:
                english[name] = texts


if __name__ == "__main__":
    main()
