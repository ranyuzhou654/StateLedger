"""Typeset the verified score tables and paired estimates used by both PDF editions."""
import argparse
import json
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
    if "replication" in studies:
        grouped = audit(EVIDENCE / "primary-trace.jsonl.xz")
        outputs["question_mix"] = question_mix(studies, grouped)
        outputs["mix_plot"] = mix_plot(grouped["replication"])
    if not partial:
        outputs.update(lme=lme_table(load("lme-scores")), stale=stale_table(load("stale-scores")),
                       external=transfer_budget(load("lme-usage"), load("stale-usage")),
                       wording=wording(), contrast=contrast(), timing=timing(), evidence_pairs=evidence_pairs())
    for name, content in outputs.items():
        path = dest / f"{name}.tex"
        path.write_text("% Generated by scripts/build_report_data.py\n" + content + "\n")
    print(f"{len(outputs)} report elements written to {dest}")


def main():
    global EVIDENCE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    parser.add_argument("--partial", action="store_true", help="Preview primary tables only")
    parser.add_argument("--dest", type=Path, default=OUTPUT)
    parser.add_argument("--split", choices=tuple(LABEL))
    args = parser.parse_args()
    if (args.partial or args.split) and args.dest.resolve() == OUTPUT.resolve():
        parser.error("Use --dest for a partial preview")
    EVIDENCE = args.evidence
    check_hashes(EVIDENCE)
    studies = {s: study(EVIDENCE, s) for s in ([args.split] if args.split else LABEL)}
    generate(studies, args.dest, args.partial or bool(args.split))


if __name__ == "__main__":
    main()
