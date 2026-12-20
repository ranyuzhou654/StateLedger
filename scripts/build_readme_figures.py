"""Render the README charts from the same frozen observations as the report."""
import argparse
from html import escape

from scripts.report_inputs import grouped
from scripts.verify_report import EVIDENCE, check_hashes, read_csv

OUT = EVIDENCE.parent / "readme"
INK, MUTED, TEAL, RUST = "#132f3c", "#486070", "#007363", "#af451f"
SL, FREE = "stateledger", "llm_free"
METHODS = {
    "window": "B0  滑动窗口", "summary": "B1  滚动摘要", "rag": "B2  检索",
    FREE: "B3  自由更新", "full_context": "B4  全文", "ablation_no_det": "Rewrite",
    "stateledger_never": "Never", SL: "Selective", "stateledger_always": "Always",
}


def text(x: float, y: float, label: str, size: int = 19, color: str = INK, weight: int = 500,
         anchor: str = "start") -> str:
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" '
            f'text-anchor="{anchor}">{escape(str(label))}</text>')


def svg(width: int, height: int, title: str, rows: list) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">',
        f'<title id="title">{title}</title>',
        '<style>text{font-family:Arial,"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;'
        'font-variant-numeric:tabular-nums}</style>',
        '<rect width="100%" height="100%" rx="12" fill="#f5f8f9"/>',
        *rows, '</svg>', ''
    ])


def retention(rows: list, totals: dict, small: bool) -> str:
    # Preserve order within each kind so a position refers to the same event in both grids.
    matched = [r for r in rows if r[SL+"_before"] == r[FREE+"_before"] == "1"]
    groups = [(name, [r for r in matched if r["kind"] == k])
              for k, name in (("historical", "回忆"), ("hypothetical", "假设"), ("third_party", "转述"))]
    if sum(len(group) for _, group in groups) != len(matched):
        raise ValueError("Unknown distraction category")
    width, height, pitch = (432, 312, 12) if small else (900, 248, 17)
    body = [
        '<defs><rect id="kept" x="-0.39" y="-0.39" width=".78" height=".78" rx=".18" fill="#008574"/>'
        '<path id="lost" d="M-.27-.27 .27.27 M.27-.27-.27.27" stroke="#c25528" stroke-width=".17" '
        'stroke-linecap="round"/></defs>'
    ]
    body.append(text(18 if small else 30, 32 if small else 35, "干扰后仍正确", 17 if small else 20, INK, 700))
    for offset, symbol, label in [(162, "kept", "保留"), (82, "lost", "丢失")]:
        body += [f'<use href="#{symbol}" transform="translate({width-offset} 26) scale(15)"/>',
                 text(width-offset+13, 32, label, 16, MUTED)]
    for i, (method, label) in enumerate(((SL, "StateLedger"), (FREE, "B3 自由更新"))):
        y = 113 + i*122 if small else 113 + i*78
        kept = sum(int(r[method+"_after"]) for r in matched)
        t = totals[method]["totals"]
        if (t["matched_at_risk"], t["matched_lost"]) != (len(matched), len(matched)-kept):
            raise ValueError("Retention counts disagree with per-dialogue evidence")
        color = RUST if i else TEAL
        body += [text(18 if small else 30, y-6 if small else y+7, label, 20, INK, 700),
                 text(width-18 if small else 870, y-6 if small else y+9, f"{kept} / {len(matched)}",
                      22 if small else 27, color, 700, "end")]
        x = 22 if small else 216
        for name, group in groups:
            cols = (len(group)+2)//3
            if not i:
                body.append(text(x+(cols-1)*pitch/2, 68, f"{name} {len(group)}", 16 if small else 18,
                                 MUTED, 600, "middle"))
            for j, r in enumerate(group):
                px = x + (j % cols)*pitch
                py = y + (24 if small else -pitch) + (j // cols)*pitch
                symbol = "kept" if int(r[method+"_after"]) else "lost"
                body.append(f'<use href="#{symbol}" transform="translate({px} {py}) scale({pitch})"/>')
            x += cols*pitch + (22 if small else 24)
        if not i:
            line = 199 if small else 152
            body.append(f'<path d="M18 {line}H{width-18}" stroke="#d3dfe3"/>')
    return svg(width, height, "双方事先均记对的事实在干扰后的保留情况", body)


def methods(totals: dict, small: bool) -> str:
    width, pad, start, span, size = (432, 13, 129, 67, 16) if small else (900, 30, 224, 304, 20)
    acc, stale, writes = (257, 340, 418) if small else (613, 747, 868)
    body = []
    for x, title in [(pad, "方法"), (acc, "正确率 ↑"), (stale, "误用 ↓"), (writes, "写调用")]:
        body.append(text(x, 36, title, size, MUTED, 600, "start" if x == pad else "end"))
    for y in (55, 334):
        body.append(f'<path d="M{pad} {y}H{width-pad}" stroke="#c3d4d9"/>')
    base = totals[SL]["totals"]
    for row, (method, label) in enumerate(METHODS.items()):
        t = totals[method]["totals"]
        if (t["n"], t["stale_n"]) != (base["n"], base["stale_n"]):
            raise ValueError("Methods do not have comparable denominators")
        pct = 100*t["ok"]/t["n"]
        y = 84 + 45*row + (10 if row >= 6 else 0)
        color = {SL: TEAL, FREE: RUST}.get(method, INK)
        if method == SL:
            body.append(f'<rect x="4" y="{y-27}" width="{width-8}" height="42" rx="6" fill="#dbf2eb"/>')
        body += [f'<rect x="{start}" y="{y-10}" width="{span}" height="10" rx="3" fill="#dee7eb"/>',
                 f'<rect x="{start}" y="{y-10}" width="{span*pct/100:.2f}" height="10" rx="3" '
                 f'fill="{color if color != INK else "#7094a7"}"/>']
        for x, value in [(pad, label), (acc, f"{pct:.1f}%"), (stale, f"{100*t['stale_bad']/t['stale_n']:.1f}%"),
                         (writes, f"{t['write_calls']:,}")]:
            body.append(text(x, y, value, size, color, 700 if color != INK else 500, "start" if x == pad else "end"))
    return svg(width, 482, "九种记忆方法的回答正确率、旧值误用率与写入调用次数", body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare published charts without rewriting them")
    args = parser.parse_args()
    check_hashes(EVIDENCE)
    totals = grouped(read_csv(EVIDENCE/"replication-counts.csv"), [])["methods"]
    rows = read_csv(EVIDENCE/"replication-retention.csv")
    for small in (False, True):
        for name, drawing in (("retention", retention(rows, totals, small)), ("methods", methods(totals, small))):
            path = OUT / (name + ("-mobile" if small else "") + ".svg")
            if args.check:
                if path.read_bytes() != drawing.encode():
                    raise SystemExit(f"Stale chart: {path}")
            else:
                path.write_bytes(drawing.encode())
            print(path.relative_to(OUT.parent.parent.parent))


if __name__ == "__main__":
    main()
