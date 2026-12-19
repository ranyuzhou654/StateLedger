"""Typeset the verified score tables and paired estimates used by both PDF editions."""
import argparse
import json
import tempfile
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

if __package__:
    from .audit_question_mix import GROUPS, audit
    from .report_inputs import read_csv, study
    from .verify_report import check_hashes, overlap
else:
    from audit_question_mix import GROUPS, audit
    from report_inputs import read_csv, study
    from verify_report import check_hashes, overlap

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/report/evidence"
OUTPUT = ROOT / "docs/report/generated"
SL, B3, B4 = "stateledger", "llm_free", "full_context"
NEVER, ALWAYS, REWRITE = "stateledger_never", "stateledger_always", "ablation_no_det"
NAMES = {"window": "B0 · Window", "summary": "B1 · Summary", "rag": "B2 · RAG", B3: "B3 · Free",
         B4: "B4 · Full", REWRITE: "Rewrite", NEVER: "Never", SL: "Selective", ALWAYS: "Always"}
LABEL = {"test": "A", "replication": "R"}
TYPES = {
    "current_after_update": ("Current after change", "变动后当前值"),
    "history": ("Previous value", "前一版本"),
    "as_of": ("On a given date", "指定日期"),
    "premise": ("Premise check", "前提核查"),
    "correction": ("Correction", "纠错"),
    "ever_after_correction": ("Ever after correction", "纠错后曾经题"),
    "temporal_negation": ("Cessation", "结束后当前题"),
    "ever_after_negation": ("Ever after cessation", "结束后曾经题"),
    "evidence_withdrawal": ("Withdrawal", "撤回证据"),
    "historical_robust": ("Recollection", "回忆干扰"),
    "distractor_robust": ("Other distraction", "假设或他人干扰"),
    "reaffirmed": ("Reaffirmation", "重申"),
    "stable": ("Stable fact", "稳定事实"),
}


def load(tag: str) -> dict:
    return json.loads((EVIDENCE / f"{tag}.json").read_text(encoding="utf-8"))


def lang(en: str, cn: str) -> str:
    return r"\lang{" + en + "}{" + cn + "}"


def hi(s: str) -> str:
    return r"\ac{" + s + "}"


def display(value: float, digits: int, sign: bool = False) -> str:
    # The archive stores decimal point estimates. Avoid platform-dependent display of halfway cases.
    rounded = Decimal(str(value)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    return format(rounded, "+f" if sign else "f").replace("-", "−")


def interval(stat: dict, digits: int = 1) -> str:
    return "[" + ", ".join(display(v, digits) for v in stat["ci"]) + "]"


def signed(stat: dict, digits: int = 1) -> str:
    return display(stat["pct"], digits, True)


def rate(stat: dict) -> str:
    return display(stat["pct"], 1) if stat else "—"


def fraction(stat: dict) -> str:
    return f"{stat['num']:,}/{stat['den']:,}"


def table(rows: list, small: bool = False, group: str = "") -> str:
    """Use explicit LaTeX row terminators so a following [confidence interval] stays data."""
    count = len(rows[0])
    lines = [(r"{\smalltab" if small else r"{\tabfont") + r"\setlength{\tabcolsep}{2.3pt}",
             r"\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}l" + "r" * (count-1) + "@{}}",
             r"\tblstart"]
    if group:
        lines.append(group)
    for i, row in enumerate(rows):
        if isinstance(row, str):
            lines.append(row)
            continue
        if len(row) != count:
            raise ValueError(f"Inconsistent table row {row}")
        lines.append(" & ".join(map(str, row)) + r"\\")
        if i == 0:
            lines.append(r"\midrule")
    return "\n".join(lines + [r"\tblend", r"\end{tabular*}\par}"])


def retention(folder: Path) -> dict:
    """The cover uses every event. Table 5 conditions on two initially correct values."""
    sources = {name: read_csv(folder / f"{s}-retention.csv") for name, s in (("A", "test"), ("R", "replication"))}
    macros = []
    types = (("historical", "Recollection", "过去的经历"), ("hypothetical", "Hypothetical", "假设情况"),
             ("third_party", "Third party", "他人情况"), ("all", "All matched", "合计"),
             ("strict", "Stricter value rule", "严格值匹配"))
    for letter, events in sources.items():
        if len(events) != 120 or {r["kind"] for r in events} != {x[0] for x in types[:3]}:
            raise ValueError("Unexpected retention events")
        for m, label in ((SL, "Selective"), (B3, "Free")):
            for time in ("before", "after"):
                n = sum(int(r[f"{m}_{time}"]) for r in events)
                macros.append("\\def\\" + label + time.title() + letter + "{" + str(n) + "}")
    side = [lang("Matched", "均正确"), "Selective", "B3"]
    rows = [[lang("Distractor", "干扰类型"), *side, *side]]
    for kind, en, zh in types:
        cells = [hi(lang(en, zh)) if kind == "all" else lang(en, zh)]
        suffix = "_strict" if kind == "strict" else ""
        for events in sources.values():
            selected = [r for r in events if kind in ("all", "strict") or r["kind"] == kind]
            matched = [r for r in selected if all(int(r[m+"_before"+suffix]) for m in (SL, B3))]
            lost = [str(sum(1-int(r[m+"_after"+suffix]) for r in matched)) for m in (SL, B3)]
            cells.append(f"{len(matched)}/{len(selected)}")
            cells.extend([hi(lost[0]), r"\textbf{" + lost[1] + "}"] if kind == "all" else lost)
        rows.append(cells)
    group = (r"& \multicolumn{3}{c}{\lang{Original (A)}{原评测 A}} & \multicolumn{3}{c}{\lang{Replication (R)}{复验 R}}\\"
             "\n" + r"\cmidrule(lr){2-4}\cmidrule(l){5-7}")
    provenance = [["", lang("Known target", "有明确答案"), lang("Record found", "有支持记录"),
                   lang("Value correct", "值正确"), lang("+ Source correct", "再要求来源正确"),
                   lang("+ Exact span", "再要求原文吻合")]]
    for split, label in LABEL.items():
        probes = read_csv(folder / f"{split}-provenance.csv")
        columns = ("cited", "correct", "joint", "verbatim")
        provenance.append([label, len(probes), *(sum(int(p[k]) for p in probes) for k in columns)])
    return {"cover_counts": "\n".join(macros), "retention": table(rows, group=group), "provenance": table(provenance)}


def answers(d: dict) -> str:
    rows = [[lang("Method", "方法"), lang("Correct", "答对"), r"Acc.\,$\uparrow$", r"95\% CI", r"CFA $\uparrow$",
             r"SMR $\downarrow$", r"PRO $\downarrow$", r"Wrong $\downarrow$", r"FIR $\downarrow$"]]
    for m, name in NAMES.items():
        z = d["all"]["methods"][m]["metrics"]
        a = z["overall"]
        if m == NEVER:
            rows.append(r"\midrule")
        cells = [name, str(a["num"]), rate(a), interval(a)] + [rate(z.get(k)) for k in ("cfa", "smr", "pro", "wrong", "fir")]
        rows.append([hi(c) for c in cells] if m == SL else cells)
    return table(rows)


def brief(d: dict) -> str:
    rows = [[lang("Method", "方法"), lang("Correct", "答对"), r"Acc.\,\%", "CFA", "SMR",
             lang("Withdrawn", "撤回后误用"), lang("Source", "来源匹配"), lang("Writes", "写调用"), lang("Reads", "读调用")]]
    for m, name in NAMES.items():
        if m == NEVER:
            rows.append(r"\midrule")
        scores = d["all"]["methods"][m]
        z, t = scores["metrics"], scores["totals"]
        cells = [name, fraction(z["overall"]), rate(z["overall"]), fraction(z["cfa"]), fraction(z["smr"]),
                 fraction(d["withdrawal"][m]), fraction(z["source"]) if "source" in z else "—",
                 f"{t['write_calls']:,}", f"{t['read_calls']:,}"]
        rows.append([hi(c) for c in cells] if m == SL else cells)
    return table(rows, small=True)


def endpoints(studies: dict) -> str:
    rows = [[lang("Endpoint", "指标"), "Selective", "B3", lang("Difference", "差值"),
             r"95\% CI", lang("Lower / higher", "较低 / 较高")]]
    for split, d in studies.items():
        if len(rows) > 1:
            rows.append(r"\midrule")
        for field, label in (("fir", "FIR"), ("smr", "SMR"), ("mur", "MUR"), ("overall", "Acc."), ("cfa", "CFA")):
            a, b = [d["all"]["methods"][m]["metrics"][field] for m in (SL, B3)]
            score = d["all"]["paired"][f"{SL}-{B3}/{field}"]
            cells = [LABEL[split] + r"\quad " + label, fraction(a), fraction(b), signed(score, 2), interval(score, 2),
                     f"{score['losses']} / {score['wins']}"]
            rows.append([hi(v) for v in cells] if field in ("fir", "smr") and split == "replication" else cells)
    return table(rows)


def effects(studies: dict) -> str:
    """Contrast direction is always Selective minus comparator on accuracy."""
    out = [r"\begin{center}",
           r"\begin{tikzpicture}[x=1mm,y=1mm,font=\sffamily\fontsize{10.1}{12}\selectfont,inner sep=0pt]"]
    methods = ("window", "summary", "rag", B3, B4, REWRITE, NEVER, ALWAYS)
    scale = 1.70
    def coord(delta):
        if not -4 <= delta <= 54:
            raise ValueError(f"Delta outside graph: {delta}")
        return 38 + scale * delta
    for x in (0, 10, 20, 30, 40, 50):
        u = f"{coord(x):.2f}"
        style = "Muted" if x == 0 else "Rule,densely dashed"
        out.append(rf"\draw[{style}] ({u},-61)--({u},3.7);")
        out.append(rf"\node[text=Muted] at ({u},-65){{{x}}};")
    for k, text, color in ((139, "A", "Cold"), (157, "R", "Teal")):
        out.append(rf"\node[text={color},font=\sffamily\bfseries] at ({k},7){{{text}}};")
    out += [r"\node[anchor=west,text=Muted] at (0,7){\lang{Comparator}{参照方法}};",
            r"\node[text=Muted] at (80,7){\lang{Accuracy difference in percentage points}{正确率差值（百分点）}};"]
    for i, m in enumerate(methods):
        y = -8.04*i
        out.append(rf"\node[text=Ink,anchor=west] at (0,{y}){{{NAMES[m]}}};")
        for split, d in studies.items():
            comp = d["all"]["paired"][f"{SL}-{m}/overall"]
            lower, middle, upper = [coord(x) for x in (comp["ci"][0], comp["pct"], comp["ci"][1])]
            color, pos, shift = ("Cold", 139, 1.36) if split == "test" else ("Teal", 157, -1.36)
            v = y + shift
            out.append(rf"\draw[{color},line width=1.04pt] ({lower:.3f},{v})--({upper:.3f},{v});")
            if split == "test":
                out.append(rf"\draw[Cold,fill=white,line width=1pt] ({middle:.3f},{v}) circle(.96);")
            else:
                out.append(rf"\fill[Teal] ({middle-.97:.3f},{v-.97:.3f}) rectangle ({middle+.97:.3f},{v+.97:.3f});")
            out.append(rf"\node[text={color}] at ({pos},{y}){{{signed(comp)}}};")
    return "\n".join(out + [r"\end{tikzpicture}", r"\end{center}"])


def typed(studies: dict) -> str:
    methods = (SL, NEVER, B3, "rag", B4)
    headers = [lang("Probe", "题型")] + ["n", "Sel.", "Nev.", "B3", "B2", "B4"] * len(studies)
    groups = " & " + " & ".join(r"\multicolumn{6}{c}{" + LABEL[s] + "}" for s in studies) + r"\\"
    rows = [headers]
    for t, label in TYPES.items():
        row = [lang(*label)]
        for d in studies.values():
            z = d["by_type"]
            if set(z[SL]) != set(TYPES) or len({z[m][t]["n"] for m in methods}) != 1:
                raise ValueError("Question type counts disagree")
            row += [z[SL][t]["n"]] + [hi(str(z[m][t]["ok"])) if m == SL else z[m][t]["ok"] for m in methods]
        rows.append(row)
    return table(rows, small=True, group=groups)


def subsets(studies: dict) -> str:
    labels = dict(direct=("Direct", "直述"), conversational=("Conversational", "会话式"),
                  indirect=("Indirect", "间接"), verified=("No automatic flags", "无自动告警"),
                  no_review_flags=("No flags of either kind", "两类告警均无"), unpiloted=("Never piloted", "未试跑"))
    rows = [[lang("Subset", "子集"), lang("Histories", "对话"), "n", "Sel.", "B3", "B4", r"$\Delta$",
             r"95\% CI"]]
    for split, d in studies.items():
        if len(rows) > 1:
            rows.append(r"\midrule")
        for key, label in labels.items():
            if key == "unpiloted" and split != "test":
                continue
            s = d[key]
            diff = s["paired"][f"{SL}-{B3}/overall"]
            rows.append([LABEL[split] + r"\quad " + lang(*label), s["n_dialogues"], diff["den"],
                         *[rate(s["methods"][m]["metrics"]["overall"]) for m in (SL, B3, B4)],
                         signed(diff), interval(diff)])
    return table(rows, small=True)


def costs(studies: dict) -> str:
    rows = [[lang("Method", "方法"), "W", "W-in", "W-out", "R", "R-in", "R-out",
             lang("Per chat", "每段"), lang("Per Q", "每题"), lang("Per hit", "每答对一题")]]
    for split, d in studies.items():
        if len(rows) > 1:
            rows.append(r"\midrule")
        for m, label in NAMES.items():
            a = d["all"]["methods"][m]["totals"]
            sides = [a[f"{side}_{k}"] for side in ("write", "read")
                     for k in ("calls", "prompt_tokens", "completion_tokens")]
            tokens = sum(sides) - sides[0] - sides[3]
            rows.append([LABEL[split] + r"\enspace " + (hi(label) if m == SL else label),
                         *[f"{v:,}" for v in sides],
                         *[f"{tokens/n:,.0f}" for n in (d["all"]["n_dialogues"], a["n"], a["ok"])]])
    return table(rows, small=True)


def policies(studies: dict) -> str:
    rows = [[lang("Policy", "策略"), lang("Correct", "答对"), "FIR", "MUR", lang("Write calls", "写入调用"),
             lang("Reviews", "复核"), lang("M4 in", "M4 输入"), lang("M4 out", "M4 输出")]]
    for split, d in studies.items():
        if len(rows) > 1:
            rows.append(r"\midrule")
        for m in (NEVER, SL, ALWAYS):
            mm = d["all"]["methods"][m]
            z, t = mm["metrics"], mm["totals"]
            vals = [LABEL[split]+r"\quad "+NAMES[m], fraction(z["overall"]), rate(z["fir"]), rate(z["mur"])]
            vals += [f"{t[key]:,}" for key in ("write_calls", "adjudicator_calls", "adjudicator_prompt_tokens",
                                               "adjudicator_completion_tokens")]
            rows.append([hi(v) for v in vals] if m == SL else vals)
    return table(rows)


def policy_pairs(studies: dict) -> str:
    rows = [[lang("Reference", "对照"), lang("Fixed", "改对"), lang("Broken", "改错"), lang("Nonzero", "净差非零"),
             r"$\Delta$", r"95\% CI", r"$p$"]]
    for split, d in studies.items():
        for m in (NEVER, ALWAYS):
            s = d["all"]["paired"][f"{SL}-{m}/overall"]
            rows.append([LABEL[split]+r"\quad "+NAMES[m], s["fixed"], s["broken"], s["wins"] + s["losses"],
                         signed(s, 2), interval(s, 2), f"{s['p_flip']:.4f}"])
    return table(rows)


def ledger(studies: dict) -> str:
    rows = [[lang("Writer", "写入方法"), "FIR", lang("Strict", "严格"), lang("Extra", "误填"), "MUR",
             lang("Ops", "全轮操作"), lang("Keep", "应保持"), lang("Source", "条件来源"), lang("Joint", "联合来源")]]
    for split, d in studies.items():
        if len(rows) > 1:
            rows.append(r"\midrule")
        for m in [B3, "ops_values", "ops_types", REWRITE, NEVER, SL, ALWAYS]:
            if m not in d["all"]["methods"]:
                continue
            z = d["all"]["methods"][m]["metrics"]
            label = NAMES.get(m) or {"ops_values": "B3 + values", "ops_types": "B3 + types"}[m]
            cells = [LABEL[split]+r"\quad "+label] + [rate(z[k]) for k in
                     ("fir", "strict_fir", "spurious", "mur", "all_turns", "no_change", "source", "joint_source")]
            rows.append([hi(v) for v in cells] if m == SL else cells)
    return table(rows, small=True)


def controls(studies: dict) -> str:
    rows = [[lang("Comparison", "对照"), lang("Left", "左"), lang("Right", "右"), r"$\Delta$", r"95\% CI"]]
    for split, d in studies.items():
        if len(rows) > 1:
            rows.append(r"\midrule")
        for a, b, label in [(NEVER, "rewrite_m3", ("Executor vs rewrite, M3", "规则执行与重写，同用 M3")),
                            ("never_full", REWRITE, ("Executor vs rewrite, generic", "规则执行与重写，同用通用读法")),
                            (NEVER, "never_full", ("M3 vs generic, executor", "M3 与通用读法，同用规则执行")),
                            ("rewrite_m3", REWRITE, ("M3 vs generic, rewrite", "M3 与通用读法，同用重写")),
                            ("free_m3", B3, ("M3 vs original, B3", "M3 与原读法，同用 B3")),
                            (SL, "free_m3", ("Selective vs B3, M3", "Selective 与 B3，同用 M3"))]:
            diff = d["all"]["paired"][f"{a}-{b}/overall"]
            rows.append([LABEL[split]+r"\quad "+lang(*label), *[
                rate(d["all"]["methods"][m]["metrics"]["overall"]) for m in (a, b)], signed(diff), interval(diff)])
    return table(rows)


def operators(studies: dict) -> str:
    rows = [[lang("Measure", "指标"), lang("With type", "含类别"), lang("Value fields", "值字段"),
             r"$\Delta$", r"95\% CI"]]
    for split, d in studies.items():
        for field in ("fir", "smr", "overall"):
            diff = d["all"]["paired"][f"ops_types-ops_values/{field}"]
            rows.append([LABEL[split]+r"\quad "+("Acc." if field == "overall" else field.upper()),
                         *[rate(d["all"]["methods"][m]["metrics"][field]) for m in ("ops_types", "ops_values")],
                         signed(diff, 2), interval(diff, 2)])
    return table(rows)


EXTERNAL = {
    "rag": ("RAG · 5 turns", "RAG · 五条原话"), "stateledger_open": ("Open ledger", "开放账本"),
    "all_active": ("All active", "全部活动项"), "all_versions": ("All versions", "全部版本"),
    "hybrid": ("Ledger + RAG", "账本与检索"), "all_user": ("All users", "全部用户发言"),
    "full_context": ("Tail · 14k", "末尾 14k 字符"), "untruncated": ("Uncut", "双方全文")}


def lme_table(d: dict) -> str:
    grouped = d["all"]
    rows = [[lang("Evidence", "证据"), lang("Correct", "答对"), "Acc.", r"95\% CI", r"$\Delta$", r"95\% CI",
             lang("Known", "已知"), lang("Abst.", "弃答")]]
    for m, name in EXTERNAL.items():
        score = grouped["methods"][m]
        diff = grouped["deltas"].get(m)
        rows.append([lang(*name), fraction(score), rate(score), interval(score), signed(diff) if diff else "—",
                     interval(diff) if diff else "—", f"{d['answerable']['methods'][m]['num']}/72",
                     f"{score['num']-d['answerable']['methods'][m]['num']}/6"])
    return table(rows, small=True)


def stale_table(d: dict) -> str:
    rows = [[lang("Evidence", "证据"), "SR", "PR", "IPA", "SR", "PR", "IPA", lang("Macro", "宏平均"),
             lang("Passed", "通过")]]
    for m in ("rag", "stateledger_open", "hybrid", "all_user"):
        cells = d["official"][m]
        rows.append([lang(*EXTERNAL[m]), *[f"{cells[t + ' ' + s]:.1f}" for t in ("T1", "T2")
                      for s in ("SR", "PR", "IPA")], hi(f"{cells['Overall']:.1f}"),
                     fraction(d["all"]["methods"][m])])
    group = r"& \multicolumn{3}{c}{T1} & \multicolumn{3}{c}{T2} & \multicolumn{2}{c}{\lang{All}{总体}}\\"
    return table(rows, group=group)


def transfer_budget(lme: dict, stale: dict) -> str:
    rows = [[lang("Evidence", "证据"), "W", "W-in", "W-out", "R", "R-in", "R-out",
             lang("W embed", "写向量"), lang("R embed", "读向量")]]
    for label, d in (("LME", lme), ("STALE", stale)):
        rows.append(r"\multicolumn{9}{@{}l}{\textbf{" + label + r"}}\\")
        for m, name in EXTERNAL.items():
            if m not in d:
                continue
            cost = d[m]
            rows.append([lang(*name), *[f"{cost[side][k]:,}" for side in ("write", "read")
                         for k in ("calls", "prompt_tokens", "completion_tokens")],
                         *[f"{cost.get(k, {}).get('calls', 0):,}" for k in ("indexing", "query")]])
        if label == "LME":
            rows.append(r"\midrule")
    return table(rows, small=True)


def evidence_pairs() -> str:
    cols = ["n", lang("Hybrid", "合用"), lang("All user", "用户全文")]
    rows = [[lang("Which is correct?", "答对的方法"), *cols, *cols]]
    groups = r"& \multicolumn{3}{c}{LongMemEval} & \multicolumn{3}{c}{STALE}\\"
    bins = [overlap(read_csv(EVIDENCE / f"{tag}.csv")) for tag in ("lme", "stale")]
    for key, en, cn in (("both", "Both", "都对"), ("raw_only", "RAG only", "仅检索对"),
                        ("facts_only", "Ledger only", "仅账本对"), ("neither", "Neither", "都错")):
        rows.append([lang(en, cn), *[t[key][k] for t in bins for k in ("n", "hybrid", "all_user")]])
    return table(rows, small=True, group=groups)


def guard_scores(studies: dict) -> str:
    rows = [[lang("Writer", "写入器"), lang("Routed", "切换"), lang("Fixed", "改对"),
             lang("Broken", "改错"), lang("Correct", "答对"), r"$\Delta$", r"95\% CI",
             lang("Extra R-in", "新增读入")]]
    for split, d in studies.items():
        guard = load(split + "-diagnostics")["guard"]
        for m in (SL, NEVER):
            record = guard[m]
            v, diff = record["totals"], record["paired"]["overall"]
            extra = record["usage"]["read"]["prompt_tokens"] - d["all"]["methods"][m]["totals"]["read_prompt_tokens"]
            rows.append([LABEL[split]+r"\quad "+NAMES[m], v["routed"], v["gained"], v["lost"],
                         f"{v['ok']}/{v['n']}", signed(diff, 2), interval(diff, 2), f"{extra:+,}"])
    return table(rows, small=True)


def rating(studies: dict) -> str:
    rows = [[lang("Dimension", "判分维度"), lang("Agree", "一致"), lang("Original only", "仅原判为是"),
             lang("Review only", "仅复核为是"), lang("Agreement", "一致率"), r"$\kappa$"]]
    for split in studies:
        if len(rows) > 1:
            rows.append(r"\midrule")
        audit = load(split + "-diagnostics")["review"]["metrics"]
        for k, label in (("correct", ("Correct", "正确")), ("used_stale", ("Stale", "过期误用")),
                         ("used_wrong", ("Distractor", "干扰误用"))):
            r = audit[k]
            rows.append([LABEL[split]+r"\quad "+lang(*label), f"{r['agree']}/{r['n']}",
                         r["original_only"], r["review_only"], f"{r['pct']:.1f}",
                         f"{r['kappa']:.3f}" if r["kappa"] is not None else "—"])
    return table(rows)


def timing() -> str:
    data = load("cache-timing")
    rows = [[lang("Method", "方法"), lang("Cold (s)", "冷缓存（秒）"), lang("Warm (ms)", "热缓存（毫秒）"),
             lang("W hits", "热写命中"), lang("R hits", "热读命中"), lang("Reviews", "复核数"), lang("M4 (s)", "裁决（秒）")]]
    for m, name in NAMES.items():
        t = data["methods"][m]
        warm = t["warm"][0]["usage"]
        review = t["cold"]["usage"]["adjudicator"]
        if review["cached_calls"]:
            raise ValueError("Need direct review latencies in the cold timing run")
        rows.append([name, f"{t['cold']['seconds']:.1f}", f"{t['warm_median_s']*1000:.1f}",
                     warm["write"]["cached_calls"], warm["read"]["cached_calls"],
                     review["triggers"], f"{review['latency']:.1f}" if review["triggers"] else "—"])
    return table(rows, small=True)


def wording() -> str:
    d = load("wording-scores")
    rows = [[lang("Reader", "读取方法"), lang("Original", "原题"), lang("Reworded", "改写后"),
             lang("Difference", "差值"), r"95\% CI", lang("Clear", "无疑点"), "CFA", "SMR"]]
    for m in (B3, B4, SL, "assisted"):
        base = d["all"]["methods"].get(m+"_original")
        diff = d["all"]["deltas"][m] if m == "assisted" else d[f"vs_original_{m}"]["deltas"][m]
        rows.append([NAMES.get(m, lang("Assisted", "检索辅助")), rate(base), rate(d["all"]["methods"][m]),
                     signed(diff), interval(diff), rate(d["clear"]["methods"][m]),
                     rate(d["current"]["methods"][m]), rate(d["smr"]["methods"][m+"_smr"])])
    return table(rows, small=True)


def contrast() -> str:
    d = load("contrast-scores")
    rows = [[lang("Method", "方法"), lang("All", "逐题"), lang("Both", "成对全对"),
             lang("Six", "六问全对"), lang("Now", "现在"), lang("Ever", "曾经")]]
    for m in (B3, B4, NEVER, SL):
        rows.append([NAMES[m], *[fraction(z["methods"][m]) for z in
                     (d["all"], d["pairs"], d["existence"], d["current"], d["ever"])]])
    return table(rows)


def decomposition(studies: dict) -> str:
    rows = [[lang("Observable event on a failed answer", "错误回答可观察到的情况"), "A", "R"][:len(studies)+1]]
    fields = {"no_tracked_event_at_source": ("No tracked candidate at the source", "来源轮没有抽到受支持的候选"),
              "missing_user_slot_at_source": ("Other candidates only at source", "来源轮有候选但缺用户目标属性"),
              "date_with_value_in_store": ("Date query with target stored", "日期题的目标值已在未撤销版本中"),
              "matched_value": ("Selected value matches the reference", "读出值与标准答案相符"),
              "other_state_or_read_mismatch": ("Other storage or reading mismatch", "其他状态或读取差异")}
    totals = {s: load(s+"-diagnostics")["stages"] for s in studies}
    for k, label in fields.items():
        rows.append([lang(*label), *[sum(c.get(k, 0) for c in by_style.values()) for by_style in totals.values()]])
    return table(rows)


def review_trial(studies: dict) -> str:
    rows = [[lang("Sample", "样本"), lang("Gated", "触发轮"), lang("Fixable", "可修复"), lang("Fixed", "改对"),
             lang("Broken", "改错"), lang("Net", "净增"), lang("Random net", "随机净增"), lang("Central 95\\%", "中央 95\\%")]]
    for split in studies:
        trial = load(split+"-gate")
        t, ref = trial["totals"], trial["random"]
        shift = [x - t["no_review"] for x in ref["interval"]]
        rows.append([LABEL[split], t["triggered_turns"], t["any_fix"], t["fixed"], t["broken"],
                     t["fixed"] - t["broken"], f"{ref['expected'] - t['no_review']:+.2f}",
                     str(shift).replace("-", "−")])
    return table(rows, small=True)


def name_scores(studies: dict) -> str:
    cols = [lang("Name", "含名"), lang("Only", "唯一"), lang("Grade", "原判"),
            lang("Check", "复核"), lang("G only", "仅原"), lang("C only", "仅复")]
    rows = [[lang("Method", "方法"), *(cols * len(studies))]]
    groups = []
    audits = {s: load(s+"_names-scores") for s in studies}
    labels = {s: read_csv(EVIDENCE / f"{s}_names.csv") for s in studies}
    for s, d in audits.items():
        groups.append(r"\multicolumn{6}{c}{" + LABEL[s] + r"\quad n=" + str(d["all"]["n"]) + "}")
    for m, title in NAMES.items():
        row = [title]
        for s, d in audits.items():
            disagreements = [int(r[m+"_grade"]) - int(r[m+"_review"]) for r in labels[s]]
            row.extend([d[k]["methods"][m+suffix]["num"] for k, suffix in
                        (("all", ""), ("unique", "_unique"), ("grade", "_grade"), ("review", "_review"))])
            row.extend((disagreements.count(1), disagreements.count(-1)))
            if row[-4] - row[-3] != row[-2] - row[-1]:
                raise ValueError("Changed audit totals")
        rows.append([hi(str(c)) for c in row] if m == SL else row)
    return table(rows, small=True, group=" & " + " & ".join(groups) + r"\\")


def drop_fields(studies: dict) -> str:
    rows = [[lang("Operation", "操作"), lang("Resolved", "取值正确"), lang("Previous", "前一版本"),
             lang("Dated", "日期题"), lang("FIR errors", "活动错误"), lang("Misses", "更新错误")]]
    for s in studies:
        data = load(s+"-diagnostics")["ablations"]
        if len(rows) > 1:
            rows.append(r"\midrule")
        for m, en, cn in (("never", "Never", "Never"), ("assertion_only", "All assertions", "全作断言"),
                          ("current_only", "Current only", "只读当前")):
            a = data[m]
            row = [LABEL[s] + r"\quad " + lang(en, cn)]
            for n, d in [("resolved", "total"), ("history_correct", "history_total"), ("as_of_correct", "as_of_total"),
                         ("false_invalidations", "fir_checks"), ("missed_updates", "required_updates")]:
                row.append(f"{a.get(n, 0)}/{a[d]}" if d in a else "—")
            rows.append(row)
    return table(rows, small=True)


def risk(studies: dict) -> str:
    rows = [[lang("Outcome", "事件"), "$n$", "Selective", "B3", r"$\Delta$", r"95\% CI"]]
    for split in studies:
        if len(rows) > 1:
            rows.append(r"\midrule")
        audit = load(split + "_misuse-scores")
        for key, title in [
            ("original", ("Original misuse", "原判误用")),
            ("all", ("Reviewed misuse", "复核误用")),
            ("excluding_dates", ("Misuse excluding date probes", "排除指定日期题后误用")),
            ("post_full", ("Misuse after correction or withdrawal", "纠错或撤回后误用")),
            ("correct", ("Reviewed correct", "复核答对")),
            ("abstain", ("Abstained on an answerable item", "参考值已知却弃答")),
        ]:
            d = audit[key]
            if d["groups"] != 60:
                raise ValueError("The sensitivity analysis must resample all dialogues")
            suffix = "_" + key if key in ("original", "correct", "abstain") else ""
            diff = d["deltas"][SL + suffix]
            rows.append([LABEL[split]+r"\quad "+lang(*title), d["n"],
                         *[d["methods"][m + suffix]["num"] for m in (SL, B3)],
                         signed(diff, 2), interval(diff, 2)])
    return table(rows, small=True)


def histories(studies: dict) -> str:
    rows = [[lang("Scope", "范围"), lang("Forms", "问句数"), "$n$", lang("Ceiling", "问句上界"),
             "Selective", "B3", lang("Swaps", "错配次数"), "Selective", "B3"]]
    for split in studies:
        if len(rows) > 1:
            rows.append(r"\midrule")
        controls = load(split + "-histories")
        for scope, title in [("all", ("All", "全部")), ("varying", ("Varying", "一问多值"))]:
            t = controls[scope]
            values = [t["methods"][m] for m in (SL, B3)]
            rows.append([LABEL[split]+r"\quad "+lang(*title), t["questions"], t["probes"], t["ceiling"],
                         *[v["own"] for v in values], f"{t['swaps']:,}", *[f"{v['swapped']:,}" for v in values]])
    return table(rows, small=True)


def versions(studies: dict) -> str:
    rows = [[lang("Observation", "观察项"), "n", "Selective", "B3", r"$\Delta$", r"95\% CI"]]
    for split, d in studies.items():
        if len(rows) > 1:
            rows.append(r"\midrule")
        v = load(split+"-diagnostics")["versions"]
        for m, col in ((SL, "a"), (B3, "b")):
            totals = d["all"]["methods"][m]["totals"]
            if (v["wrong"][col] != totals["false_invalidations"] or
                    v["from_hit"][col] + v["from_miss"][col] != v["wrong"][col] or
                    v["lost"][col] + v["both_wrong"][col] != v["end_miss"][col]):
                raise ValueError(f"Unmatched errors in {split}/{m}")
        for key, en, cn in [
            ("from_hit", "Check wrong, started right", "检查时错，起初对"),
            ("from_miss", "Check wrong, started wrong", "检查时错，起初错"),
            ("wrong", "All checkpoint errors", "全部检查点错误"),
            ("start_miss", "Version wrong at start", "版本起点错"),
            ("lost", "Right to wrong", "版本从对到错"),
            ("recovered", "Wrong to right", "版本从错到对"),
            ("end_miss", "Version wrong at end", "版本终点错"),
            ("lost_strict", "Right to wrong, strict", "从对到错，严格匹配"),
        ]:
            c = v[key]
            line = [LABEL[split]+r"\quad "+lang(en, cn), f"{c['den']:,}", str(c["a"]), str(c["b"]),
                    display(float(c["pp"]), 2, True), interval({"ci": list(map(float, [c["lo"], c["hi"]]))}, 2)]
            rows.append([hi(x) for x in line] if key in ("wrong", "end_miss") else line)
    return table(rows, small=True)


def intensity(studies: dict, folder: Path) -> str:
    rows = [[lang("Method", "方法"), lang("Read saved", "读节约"), lang("Total change", "总增幅"),
             r"95\% CI", lang("Crossing", "交点"), r"95\% CI", lang("Cheaper", "节省段数")]]
    for split, result in studies.items():
        if len(rows) > 1:
            rows.append(r"\midrule")
        measures = json.loads((folder / f"{split}-costs.json").read_text())
        for method in (B3, NEVER, SL, ALWAYS):
            stats = measures[method]
            counts = result["all"]["methods"][method]["totals"]
            for side in ("write", "read"):
                if stats[side] != sum(counts[side+"_"+t+"_tokens"] for t in ("prompt", "completion")):
                    raise ValueError(f"Stale {side} counts for {split}/{method}")
            change, cross = stats["total_change"], stats["break_even"]
            rows.append([LABEL[split]+r"\enspace "+NAMES[method], display(stats["read_saving"]["value"], 2),
                         display(change["value"], 2, True), interval(change, 2), display(cross["value"], 2),
                         interval(cross, 2), f"{stats['cheaper']}/{stats['histories']}"])
    return table(rows, small=True)


QUESTION_GROUPS = [
    ("ordinary", "Routine", "常规当前值"), ("time", "Past or dated", "前值或指定日期"),
    ("distraction", "Distraction", "干扰后"), ("revision", "End / revise", "终止、纠错或撤回"),
    ("premise", "Premise", "核验前提"),
]


def question_mix(studies: dict, results: dict) -> str:
    rows = [[lang("Question family", "问题组"), "n", "Sel.", "B3", "B4",
             r"$\Delta$ B3", r"95\% CI", r"$\Delta$ B4", r"95\% CI"]]
    for s, study in studies.items():
        if len(rows) > 1:
            rows.append(r"\midrule")
        types = {(r["method"], r["type"]): r for r in read_csv(EVIDENCE / (s+"-types.csv"))}
        for key, en, cn in QUESTION_GROUPS:
            r = results[s][key]
            for m in (SL, B3, B4):
                if any(sum(int(types[m, k][field]) for k in GROUPS[key]) != expected
                       for field, expected in (("ok", r["correct"][m]), ("n", r["n"]))):
                    raise ValueError(f"Trace and question counts differ at {key}/{m}")
            cells = [LABEL[s] + r"\quad " + lang(en, cn), r["n"], *(r["correct"][m] for m in (SL, B3, B4)),
                     signed(r[B3]), interval(r[B3]), signed(r[B4]), interval(r[B4])]
            rows.append([hi(str(v)) for v in cells] if key == "time" else cells)
        for m in (SL, B3, B4):
            n = study["all"]["methods"][m]["metrics"]["overall"]
            if (sum(results[s][k]["n"] for k in GROUPS) != n["den"] or
                    sum(results[s][k]["correct"][m] for k in GROUPS) != n["num"]):
                raise ValueError(f"Question groups fail to partition {s}/{m}")
    return table(rows, small=True)


def mix_plot(d: dict) -> str:
    lines = [r"\begin{center}",
             r"\begin{tikzpicture}[x=1mm,y=1mm,font=\sffamily\small,inner sep=0pt]",
             r"\draw[Muted] (53,0)--(53,48);",
             r"\foreach \v in {20,40,60}{\draw[Rule,densely dashed] ({53+1.39*\v},0)--({53+1.39*\v},48);}",
             r"\node[anchor=west,text=Teal] at (0,52) {\textbf{Selective $-$ B3}};",
             r"\node[anchor=west,text=Cold] at (54,52) {\textbf{Selective $-$ B4}};"]
    for i, (key, en, cn) in enumerate(QUESTION_GROUPS):
        y = 43 - i * 9.5
        lines.append(rf"\node[anchor=west,text=Body] at (0,{y}) {{{lang(en, cn)}}};")
        for m, offset, color in [(B3, 1.9, "Teal"), (B4, -1.9, "Cold")]:
            diff = d[key]["correct"][SL] - d[key]["correct"][m]
            x = 53 + 1.39 * diff
            pos, side = (x+1.1, "west") if diff >= 0 else (x-1.1, "east")
            lines.append(rf"\fill[{color}] (53,{y+offset-1.1}) rectangle ({x:.2f},{y+offset+1.1});")
            lines.append(rf"\node[anchor={side},text={color},font=\sffamily\footnotesize] at ({pos:.2f},{y+offset})"
                         + r" {" + display(diff, 0, True) + "};")
    return "\n".join([*lines, r"\end{tikzpicture}", r"\end{center}"])


def writer_resources(d: dict) -> str:
    rows = [[lang("Writer", "写入方法"), lang("Calls", "调用"), lang("Reviews", "复核"),
             lang("Input", "输入"), lang("Output", "输出"), "FIR", lang("Strict", "严格"), "MUR", lang("Extra", "误填")]]
    for model, short in (("qwen", "Qwen"), ("phi", "Phi")):
        if len(rows) > 1:
            rows.append(r"\midrule")
        for m in (B3, NEVER, SL):
            r = d[model]["totals"][m]
            cols = [short + r"\quad " + NAMES[m]] + [f"{r[k]:,}" for k in
                    ("calls", "reviews", "prompt_tokens", "completion_tokens")]
            cols += [display(100*r[k]/r[n], 1) for k, n in (("false_invalidations", "fir_checks"),
                     ("strict_miss", "expected_live"), ("missed_updates", "required_updates"),
                     ("spurious_live", "expected_empty"))]
            rows.append([hi(val) for val in cols] if m == SL else cols)
    return table(rows, small=True)


def writer_effects(d: dict) -> str:
    heads = ["n", lang("Sel. / B3", "两者错数"), r"$\Delta$", r"95\% CI"]
    rows = [[lang("Error", "错误"), *heads, *heads]]
    group = r"& \multicolumn{4}{c}{Qwen3-4B} & \multicolumn{4}{c}{Phi-4-mini}\\"
    for k, en, cn in (("fir", "FIR", "FIR"), ("strict", "Strict FIR", "严格 FIR"), ("mur", "MUR", "MUR"),
                      ("extra", "Extra", "误填"), ("start", "At start", "起点错"), ("lost", "New loss", "先对后错"),
                      ("lost_strict", "Strict loss", "严格丢失"), ("end", "At end", "终点错"),
                      ("shared", "Shared start", "同起点丢失"), ("both", "Distraction", "干扰后丢失")):
        row = [lang(en, cn)]
        for model in ("qwen", "phi"):
            cmp = d[model]["paired"][k+"_"+B3]
            if cmp is None:
                row.extend(["0", "—", "—", "—"])
            else:
                row.extend([f"{cmp['den']:,}", f"{cmp['a']} / {cmp['b']}", display(float(cmp["pp"]), 1, True),
                            interval({"ci":[float(cmp["lo"]), float(cmp["hi"])]})])
        rows.append(row)
    return table(rows, small=True, group=group)


def policy_partition(totals: dict) -> str:
    macros = []
    for method, name in ((SL, "Typed"), ("policy", "Guided"), (B3, "Free")):
        item = totals[method]
        if item["from_miss"] + item["from_hit"] != item["false_invalidations"]:
            raise ValueError("The two history strata must recover the original error count")
        for field, label in (("from_miss", "Miss"), ("from_hit", "Hit"), ("false_invalidations", "Total")):
            macros.append("\\def\\Fir" + name + label + "{" + str(item[field]) + "}")
    return "\n".join(macros)


def policy_control(data: dict) -> str:
    rows = [[lang("Outcome", "观察量"), "n", "B3", "B3-P", "Sel.",
             r"B3-P $-$ B3", r"Sel. $-$ B3-P"]]
    writing = [("fir", "FIR", "FIR"), ("mur", "MUR", "MUR"), ("strict", "Strict", "严格"),
               ("extra", "Extra", "误填"), ("retention", "Loss", "丢失")]
    qa = [("overall", "Correct", "答对"), ("cfa", "CFA", "CFA"), ("smr", "SMR", "SMR"),
          ("pro", "PRO", "PRO"), ("wrong", "Wrong", "干扰")]

    def delta(stat):
        return display(float(stat["pp"]), 1, True) + " " + interval({"ci": [float(stat[k]) for k in ("lo", "hi")]})

    for model, label in (("qwen", "Qwen"), ("phi", "Phi"), ("qa", "Qwen")):
        if len(rows) > 1:
            rows.append(r"\midrule")
        effects = data["result"][model]["effects"]
        for name, en, zh in (qa if model == "qa" else writing):
            heading = label + r"\enspace " + lang(en, zh)
            a, b = effects[name+"_policy"], effects[name+"_"+SL]
            if a is None and b is None:
                rows.append([heading, 0, "—", "—", "—", "—", "—"])
                continue
            if a["a"] != b["b"] or a["den"] != b["den"]:
                raise ValueError("B3-P counts must be shared by both paired comparisons")
            rows.append([heading, f"{a['den']:,}", a["b"], hi(str(a["a"])), b["a"], delta(a), delta(b)])
    return table(rows, small=True)


def policy_mix(data: dict) -> str:
    stats = data["result"]["qa"]["effects"]
    labels = {"ordinary": lang("Routine", "常规"), "time": lang("Time", "时间"),
              "distraction": lang("Distraction", "干扰"), "revision": lang("Revision", "修订"),
              "premise": lang("Premise", "前提")}
    rows = [[lang("Net gain", "净增题数"), *labels.values(), lang("Total", "合计")]]
    for key, name in (("policy", "B3-P $-$ B3"), (SL, "Sel. $-$ B3-P")):
        diffs = [stats[k+"_"+key] for k in (*labels, "overall")]
        net = [r["a"] - r["b"] for r in diffs]
        if sum(net[:-1]) != net[-1] or sum(r["den"] for r in diffs[:-1]) != diffs[-1]["den"]:
            raise ValueError("Question groups do not recover the total prompt effect")
        rows.append([name, *(f"{n:+d}".replace("-", "−") if n else "0" for n in net)])
    return table(rows, small=True)


def policy_cost(data: dict) -> str:
    rows = [[lang("B3-P", "B3-P"), lang("Write calls", "写调用"), lang("W in", "写输入"),
             lang("W out", "写输出"), lang("Retries", "重试"), lang("Read calls", "读调用"),
             lang("R in", "读输入"), lang("R out", "读输出")]]
    for model, short in (("qwen", "Qwen"), ("phi", "Phi")):
        meta = data["meta"][model]["usage"]
        fields = ("calls", "prompt_tokens", "completion_tokens")
        rows.append([short, *[f"{meta['policy']['write'][k]:,}" for k in fields], meta["schema"]["retries"],
                     *[f"{meta['policy']['read'][k]:,}" for k in fields]])
    return table(rows, small=True)


def views(data: dict) -> str:
    rows = [[lang("Store / view", "账本与视图"), lang("All", "总对"), lang("Ord.", "普通"),
             lang("Time", "时间"), lang("Distr.", "干扰"), lang("Rev.", "修订"),
             lang("Prem.", "前提"), lang("Stale", "误用"), lang("Read tokens", "读 token")]]
    for key, en, cn in (("fixed_active", "Fixed, active", "固定，活动"), ("fixed_all", "Fixed, all", "固定，完整"),
                        ("open_active", "Open, active", "开放，活动"), ("open_all", "Open, all", "开放，完整")):
        if key == "open_active":
            rows.append(r"\midrule")
        t = data["totals"][key]
        rows.append([lang(en, cn), hi(str(t["ok"])), *(t.get(k+"_ok", 0) for k in
                     ("ordinary", "time", "distraction", "revision", "premise")), t.get("stale_bad", 0),
                     f"{t['prompt_tokens']+t['completion_tokens']:,}"])
    return table(rows, small=True)


def view_effects(data: dict) -> str:
    rows = [[lang("Difference", "差值"), lang("All", "总体正确"), lang("Time", "时间正确"),
             lang("Other probes", "其余正确"), lang("Stale use", "误用")]]
    for key, en, cn in (("fixed_open_active", "Fixed − open, active", "活动，固定减开放"),
                        ("fixed_open_all", "Fixed − open, all", "完整，固定减开放"),
                        ("fixed_history", "Add history, fixed", "固定，追加历史"),
                        ("open_history", "Add history, open", "开放，追加历史"),
                        ("interaction", "Interaction", "交互")):
        cells = [lang(en, cn)]
        for metric in ("overall", "time", "rest", "smr"):
            r = data["effects"][metric][key]
            cells.append(f"{display(r['pp'], 1, True)} [{display(r['lo'], 1)}, {display(r['hi'], 1)}]")
        rows.append(cells)
    return table(rows, small=True)


def calendar_boundaries(data: dict) -> str:
    rows = [[lang("Sample", "范围"), "$n$", lang("Day before", "前日"), lang("Change day", "当日"),
             lang("Both days", "两天皆对"), lang("By report", "记录时间"),
             lang("Net", "净增"), r"$\Delta$", "95\\% CI"]]
    for split, label in LABEL.items():
        if len(rows) > 1:
            rows.append(r"\midrule")
        for k, en, cn in (("all", "All", "全部"), ("same_day", "Same day", "同日"), ("delayed", "Delayed", "迟报")):
            d = data[split][k]
            p = d["pair"]
            if p["a"]-p["b"] != d["won"]-d["lost"]:
                raise ValueError("Changed count of boundary pairs")
            vals = [label + r"\quad " + lang(en, cn), p["den"], d["valid_before"], d["valid_on"],
                    p["a"], p["b"], str(p["a"]-p["b"]).replace("-", "−"), display(float(p["pp"]), 2, True),
                    interval({"ci": [float(p["lo"]), float(p["hi"])]}, 2)]
            rows.append([hi(str(x)) for x in vals] if k == "all" else vals)
    return table(rows, small=True)


def calendar_trial(data: dict) -> str:
    rows = [[lang("Time cue", "时间说法"), lang("Current", "当前对"), lang("Original", "原执行"),
             lang("Recomputed", "重算日期"), lang("Win / loss", "新增 / 丢失"),
             r"$\Delta$", "95\\% CI"]]
    for model, label in (("qwen", "Qwen"), ("phi", "Phi")):
        if len(rows) > 1:
            rows.append(r"\midrule")
        for k, en, cn in (("iso", "ISO date", "年月日"), ("days", "Days ago", "精确天数"),
                          ("approx", "About weeks", "约几周前"), ("absent", "Recently", "最近")):
            d = data[model][k]
            if d["den"] != 120 or d["clusters"] != 60 or d["gain"]-d["loss"] != d["a"]-d["b"]:
                raise ValueError("Changed matched calendar design")
            vals = [label + r"\quad " + lang(en, cn), d["base_current"], d["b"], d["a"],
                    f"{d['gain']} / {d['loss']}", display(float(d["pp"]), 1, True),
                    interval({"ci": [float(d["lo"]), float(d["hi"])]})]
            rows.append([hi(str(x)) for x in vals] if k == "days" else vals)
    return table(rows, small=True)


def recovery_scores(data: dict) -> str:
    rows = [[lang("Outcome", "指标"), "n", "Nev.", "Sel.", lang("Retry", "补读"),
             lang("vs. Never", "较 Never"), lang("vs. Sel.", "较 Sel.")]]

    def delta(c):
        return display(float(c["pp"]), 1, True) + " " + interval({"ci": [float(c[k]) for k in ("lo", "hi")]})

    for key, title in (("test", "A"), ("replication", "R"), ("phi", "R · Phi")):
        if len(rows) > 1:
            rows.append(r"\midrule")
        names = [("fir", "FIR", "FIR"), ("spurious", "Extra", "误填"), ("start", "Initial", "初写错误")]
        if key != "phi":
            names.extend([("overall", "Correct", "答对"), ("smr", "Misuse", "误用")])
        for metric, en, zh in names:
            stats = data[key]["paired"]
            a, b = (stats[metric+"_"+m] for m in (NEVER, SL))
            if a["a"] != b["a"] or a["den"] != b["den"]:
                raise ValueError("Inconsistent recovery counts")
            rows.append([title + r"\enspace " + lang(en, zh), f"{a['den']:,}", a["b"], b["b"],
                         hi(str(a["a"])), delta(a), delta(b)])
    return table(rows, small=True)


def recovery_cost(data: dict) -> str:
    rows = [["", lang("Reread", "重读"), lang("Added", "补写"), lang("Filler", "闲聊"), "W",
             lang("W in", "写入"), lang("W out", "写出"), "R", lang("R in", "读入"), lang("R out", "读出")]]
    for key, title in (("test", "A"), ("replication", "R"), ("phi", "R · Phi")):
        s = data[key]["second"]
        t = data[key]["totals"]["stateledger_recover"]
        rows.append([title, s["second"], s["accepted"], s.get("filler", 0)]
                    + [f"{t[side+'_'+k]:,}" for side in ("write", "read")
                       for k in ("calls", "prompt_tokens", "completion_tokens")])
    return table(rows, small=True)


def named_scores(data: dict) -> str:
    rows = [["", lang("Added", "补写"), lang("Match", "命中"), "FIR", lang("Extra", "误填"),
             lang("FIR vs. Never", "活动错误差"), lang("Extra vs. Never", "误填差")]]

    def delta(c):
        return display(float(c["pp"]), 2, True) + "  " + interval({"ci": [float(c[k]) for k in ("lo", "hi")]}, 2)

    for key, title in (("test", "A · Qwen"), ("replication", "R · Qwen"), ("phi", "R · Phi")):
        s = data[key]["second"]
        effects = data[key]["named_effect"]
        a, b = (effects[k+"_"+NEVER] for k in ("fir", "spurious"))
        rows.append([title, s["names"], s["names_matched"], a["a"], b["a"], delta(a), delta(b)])
    return table(rows, small=True)


def cost_bands(data: dict) -> str:
    """Show point-estimate minima for a log scale from 0.05 to 50, with labels at crossings."""
    from fractions import Fraction
    from math import log10
    styles = {"stateledger_recover": ("Warm", lang("Retry", "完整补读")),
              "names_only": ("Teal", lang("Two attributes", "限两类属性")),
              NEVER: ("Cold", "Never"), SL: ("Ink", "Selective")}

    def x(value):
        return 21 + 46 * log10(20 * float(value))

    out = [r"\begin{center}",
           r"\begin{tikzpicture}[x=1mm,y=1mm,inner sep=0pt,font=\sffamily\fontsize{10}{11}\selectfont]",
           r"\node[anchor=west,text=Ink] at (0,52) {\lang{Lowest weighted error count by relative cost $\lambda$}{不同误填权重 $\lambda$ 下，加权错误数最少的策略}};"]
    for tick in (0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50):
        v = x(tick)
        out += [rf"\draw[Rule] ({v:.3f},-4)--({v:.3f},44);",
                rf"\node[anchor=north,text=Muted] at ({v:.3f},-5) {{{tick}}};"]
    for (key, label), y in zip((("test", "A · Qwen"), ("replication", "R · Qwen"), ("phi", "R · Phi")),
                               (34, 17, 0), strict=True):
        out.append(rf"\node[anchor=west,text=Ink,font=\sffamily\bfseries\small] at (0,{y}) {{{label}}};")
        regions = data[key]["regions"]
        positions = [21] + [x(Fraction(r["from"])) for r in regions[1:]] + [159]
        for i, pair in enumerate(regions):
            a, b = positions[i:i+2]
            method, = pair["methods"]
            if b - a < 16:
                raise ValueError("Reinspect labels on narrow decision bands")
            color, title = styles[method]
            out += [rf"\fill[{color}] ({a:.3f},{y-4}) rectangle ({b:.3f},{y+4});",
                    rf"\node[white,font=\sffamily\bfseries\small] at ({(a+b)/2:.3f},{y}) {{{title}}};"]
            if i:
                number = display(float(Fraction(pair["from"])), 2)
                out += [rf"\draw[Ink] ({a:.3f},{y+4})--({a:.3f},{y+5.7});",
                        rf"\node[anchor=south,fill=white,text=Ink,inner sep=.6pt] at ({a:.3f},{y+5.7}) {{{number}}};"]
    return "\n".join([*out, r"\end{tikzpicture}", r"\end{center}"])


def generate(studies: dict, dest: Path, partial: bool = False) -> None:
    dest.mkdir(exist_ok=True, parents=True)
    outputs = {f"answers-{s}": answers(d) for s, d in studies.items()}
    for fn in (endpoints, effects, typed, subsets, costs, policies, policy_pairs, ledger, drop_fields, histories, versions):
        outputs[fn.__name__] = fn(studies)
    if all("review" in load(s+"_names-scores") for s in studies):
        outputs["names"] = name_scores(studies)
    elif not partial:
        raise ValueError("Both masked name checks are required for the report")
    if all("never_full" in d["all"]["methods"] for d in studies.values()):
        outputs["controls"] = controls(studies)
    if all("ops_types" in d["all"]["methods"] for d in studies.values()):
        outputs["operators"] = operators(studies)
    elif not partial:
        raise ValueError("The release needs both supplementary controls")
    outputs.update(guard=guard_scores(studies), rating=rating(studies), decomposition=decomposition(studies),
                   trial=review_trial(studies), risk=risk(studies))
    outputs["intensity"] = intensity(studies, EVIDENCE)
    if set(studies) == {"test", "replication"}:
        outputs.update(retention(EVIDENCE))
    if "replication" in studies:
        outputs["brief"] = brief(studies["replication"])
        grouped = audit(EVIDENCE / "primary-trace.jsonl.xz")
        outputs["question_mix"] = question_mix(studies, grouped)
        outputs["mix_plot"] = mix_plot(grouped["replication"])
    if not partial:
        writer = load("phi-scores")
        policy = load("policy")
        recovered = load("recovery")
        outputs.update(recovery_scores=recovery_scores(recovered), recovery_cost=recovery_cost(recovered))
        outputs.update(named_scores=named_scores(recovered), cost_bands=cost_bands(load("recovery_costs")))
        stores = load("views")
        outputs.update(views=views(stores), view_effects=view_effects(stores))
        outputs.update(policy_control=policy_control(policy), policy_cost=policy_cost(policy), policy_mix=policy_mix(policy))
        outputs["policy_partition"] = policy_partition(policy["result"]["qwen"]["totals"])
        outputs.update(calendar_boundaries=calendar_boundaries(load("boundaries")),
                       calendar_trial=calendar_trial(load("calendar")))
        outputs.update(writer_resources=writer_resources(writer), writer_effects=writer_effects(writer))
        outputs.update(lme=lme_table(load("lme-scores")), stale=stale_table(load("stale-scores")),
                       external=transfer_budget(load("lme-usage"), load("stale-usage")),
                       wording=wording(), contrast=contrast(), timing=timing(), evidence_pairs=evidence_pairs())
    for name, content in outputs.items():
        path = dest / f"{name}.tex"
        path.write_text("% Generated by scripts/build_report_data.py\n" + content + "\n")
    print(f"{len(outputs)} report elements written to {dest}")


def compare_tables(expected: Path, rebuilt: Path) -> None:
    names = {f.name for f in expected.glob("*.tex")} | {f.name for f in rebuilt.glob("*.tex")}
    changed = [name for name in sorted(names) if not (expected / name).is_file()
               or not (rebuilt / name).is_file() or (expected / name).read_bytes() != (rebuilt / name).read_bytes()]
    if changed or not names:
        raise ValueError(f"Missing, obsolete or changed report elements: {changed}")
    print(f"All {len(names)} checked-in report elements match the evidence byte for byte")


def main():
    global EVIDENCE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    parser.add_argument("--partial", action="store_true", help="Preview primary tables only")
    parser.add_argument("--dest", type=Path, default=OUTPUT)
    parser.add_argument("--split", choices=tuple(LABEL))
    parser.add_argument("--check", action="store_true", help="Compare with generated elements without overwriting them")
    args = parser.parse_args()
    if (args.partial or args.split) and args.dest.resolve() == OUTPUT.resolve():
        parser.error("Use --dest for a partial preview")
    EVIDENCE = args.evidence
    check_hashes(EVIDENCE)
    studies = {s: study(EVIDENCE, s) for s in ([args.split] if args.split else LABEL)}
    if args.check:
        with tempfile.TemporaryDirectory() as temp:
            generate(studies, Path(temp), args.partial or bool(args.split))
            compare_tables(args.dest, Path(temp))
    else:
        generate(studies, args.dest, args.partial or bool(args.split))


if __name__ == "__main__":
    main()
