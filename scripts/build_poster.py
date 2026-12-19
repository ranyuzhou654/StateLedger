"""Build self-contained academic posters and handouts from the report's compact evidence."""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POSTER = ROOT / "docs/poster"
EVIDENCE = ROOT / "docs/report/evidence"
SL, B3, B4 = "stateledger", "llm_free", "full_context"
NEVER, ALWAYS = "stateledger_never", "stateledger_always"
NAMES = {"window": "B0 · Window", "summary": "B1 · Summary", "rag": "B2 · RAG", B3: "B3 · Free",
         B4: "B4 · Full", "ablation_no_det": "Rewrite", NEVER: "Never", SL: "Selective", ALWAYS: "Always"}


def read(path: Path) -> list:
    with path.open() as file:
        return list(csv.DictReader(file))


def read_study(folder: Path, split: str) -> dict:
    rows = read(folder / f"{split}-counts.csv")
    contrasts = read(folder / f"{split}-contrasts.csv")
    pairs = {(c["left"], c["right"], c["metric"]): c for c in contrasts}
    fields = ("n", "ok", "current_ok", "current_n", "stale_bad", "stale_n", "pro_bad", "pro_n",
              "false_invalidations", "fir_checks", "missed_updates", "required_updates", "write_calls",
              "read_calls", "source_matches", "source_checks", "matched_at_risk", "matched_lost")
    methods = {}
    for m in sorted({r["method"] for r in rows}):
        subset = [r for r in rows if r["method"] == m]
        methods[m] = {k: sum(int(r[k]) for r in subset) for k in fields}
    locations = read(folder / f"{split}-retention.csv")
    states = {m: [sum(int(r[f"{m}_{p}"]) for r in locations) for p in ("before", "after")] for m in (SL, B3)}
    if len(locations) != 120 or methods[SL]["matched_at_risk"] != methods[B3]["matched_at_risk"]:
        raise ValueError("Mismatched preservation checks")
    for k, a in (("overall", "ok"), ("smr", "stale_bad"), ("fir", "false_invalidations")):
        if int(pairs[SL, B3, k]["a"]) != methods[SL][a] or int(pairs[SL, B3, k]["b"]) != methods[B3][a]:
            raise ValueError("Mismatched score and contrast")
    return dict(methods=methods, contrasts=pairs, states=states)


def num(value, digits: int = 1) -> str:
    return f"{float(value):.{digits}f}".replace("-", "−")


def delta(c: dict, digits: int = 1) -> str:
    return ("+" if float(c["pp"]) > 0 else "") + num(c["pp"], digits)


def ci(c: dict, digits: int = 1) -> str:
    return f"[{num(c['lo'],digits)}, {num(c['hi'],digits)}]"


def pct(r: dict, a: str = "ok", n: str = "n") -> str:
    return f"{100*r[a]/r[n]:.1f}%"


def grid(head: list, rows: list, extra: str = "", bold: tuple = ()) -> str:
    h = "".join(f"<th>{s}</th>" for s in head)
    body = []
    for i, row in enumerate(rows):
        if len(row) != len(head):
            raise ValueError("Inconsistent poster table")
        cells = "".join(f"<td>{v}</td>" for v in row)
        body.append('<tr class="' + ("key" if i in bold else "") + '">' + cells + '</tr>')
    return f'<table class="{extra}"><thead><tr>{h}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def block(number: str, topic: str, title: str, content: str, extra: str = "") -> str:
    return (f'<section class="block {extra}"><div class="kicker"><span>{number}</span>{topic}</div>'
            f'<h2>{title}</h2>{content}</section>')


def preservation(states: dict, tr) -> str:
    before, after = tr("Before", "干扰前"), tr("After", "干扰后")
    lines = [f'<svg viewBox="0 0 960 435" role="img" aria-label="{tr("Correct active values", "正确的活动值数量")}">',
             '<g fill="#415c67" font-size="25" text-anchor="middle">',
             f'<text x="293" y="25">{before}</text><text x="762" y="25">{after}</text>']
    for n in (0, 30, 60, 90, 120):
        y = 406 - 2.91*n
        lines.extend([f'<text x="46" y="{y+9}" text-anchor="end">{n}</text>',
                      f'<path d="M66 {y} H939" stroke="#bccfcd" stroke-dasharray="5 6" stroke-width="1.5"/>'])
    lines.append('</g>')
    for m, label, color in ((B3, "B3", "#a1411d"), (SL, "Selective", "#006b60")):
        a, b = states[m]
        y1, y2 = 406-2.91*a, 406-2.91*b
        dash = 'stroke-dasharray="16 8"' if m == B3 else ""
        lines += [f'<path d="M293 {y1} L762 {y2}" stroke="#edf6f3" stroke-width="15"/>',
                  f'<path d="M293 {y1} L762 {y2}" stroke="{color}" stroke-width="7" {dash}/>',
                  f'<g fill="{color}">']
        for x, y in ((293, y1), (762, y2)):
            lines.append(f'<circle cx="{x}" cy="{y}" r="10"/>' if m == SL else
                         f'<rect x="{x-9}" y="{y-9}" width="18" height="18"/>')
        lines += [f'<text x="267" y="{y1+10}" font-weight="bold" font-size="30" text-anchor="end">{label} · {a}</text>',
                  f'<text x="789" y="{y2+16}" font-size="46" font-weight="bold">{b}</text>', '</g>']
    return "".join(lines) + "</svg>"


def timeline(tr) -> str:
    labels = (tr("Valid from", "生效日"), tr("Asked date", "查询日"), tr("Reported", "报告日"))
    return f"""<figure><svg viewBox="0 0 810 219" role="img" aria-label="{tr("Late report of a job change","换工作后补报")}">
      <g font-size="24" fill="#465e68" text-anchor="middle">
        <text x="285" y="28">{labels[0]}</text><text x="445" y="28">{labels[1]}</text><text x="621" y="28">{labels[2]}</text>
        <text x="285" y="59">{tr("23 Feb","2 月 23 日")}</text><text x="445" y="59">{tr("5 Mar","3 月 5 日")}</text><text x="621" y="59">{tr("16 Mar","3 月 16 日")}</text>
      </g>
      <path d="M285 70 V189 M445 70 V189 M621 70 V189" stroke="#7e9699" stroke-width="2" stroke-dasharray="4 4"/>
      <g font-weight="bold" font-size="26" fill="#122e3b">
        <text x="0" y="114">{tr("Valid time","有效时间")}</text>
        <text x="0" y="176">{tr("Recorded","写入时间")}</text>
      </g>
      <path d="M158 105H285M158 167H621" stroke="#355d87" stroke-width="10"/>
      <path d="M285 105H796M621 167H796" stroke="#006b60" stroke-width="10"/>
      <g fill="#006b60"><circle cx="285" cy="105" r="10"/><circle cx="621" cy="167" r="10"/></g>
      <g font-size="24" font-weight="bold" text-anchor="middle">
       <text x="225" y="94" fill="#355d87">A</text><text x="538" y="94" fill="#006b60">B</text>
       <text x="382" y="156" fill="#355d87">A</text><text x="710" y="156" fill="#006b60">B</text>
       <text x="404" y="213" fill="#465e68">A = Orbital Freight　 ·　 B = Lumen Analytics</text>
      </g></svg></figure>"""


def problem(tr) -> str:
    answer = grid([tr("What the user says next", "用户的新说法"), tr("Now?", "现在"), tr("Ever?", "曾经")],
                  [[tr("I gave my rabbit away.", "兔子已送人，现在没养宠物。"), tr("No", "没有"), tr("Yes", "养过")],
                   [tr("I was wrong. I never had a pet.", "我说错了，从未养过宠物。"), tr("No", "没有"), tr("No", "没有")],
                   [tr("I take that claim back.", "先撤回原来的说法，得再核实。"), tr("Unknown", "未知"), tr("Unknown", "未知")]],
                  extra="example")
    return block("01", tr("Research question", "研究问题"),
                 tr("Which facts should change?", "哪句话应该改变记忆？"),
                 f"""<p>{tr("A user reports owning a rabbit. Three later statements require three different answers about pet ownership.", "用户说自己养了一只兔子。下面三种后续说法，要求系统区分现在是否养宠物和过去是否养过。")}</p>
                 {answer}<p>{tr("Can an agent retain facts that still hold while avoiding obsolete ones when it answers?", "面对回忆、假设和他人的经历，智能体能否保留仍有效的事实，同时避免拿过期信息回答？")}</p>""")


def method(tr) -> str:
    steps = [
        tr("Extract the person, attribute, value and kind of statement from this turn.", "从本轮提取人物、属性、取值和话语类别。"),
        tr("Selective reviews uncertain candidates. A change closes the old version. A correction retracts it.", "Selective 仅复核存疑候选。事实变化时结束旧版本，纠错时撤销错误记录。"),
        tr("Choose the version that answers the question and pass its evidence to the generator.", "按问题的意图与日期选取版本，把已筛选的证据交给回答模型。")]
    items = "".join(f'<div class="action"><b>{i}</b><span>{t}</span></div>' for i, t in enumerate(steps, 1))
    return block("02", tr("Method", "方法"), tr("A ledger with two clocks", "一本账，记录两种时间"),
                 items + timeline(tr) + '<p class="annotation">' +
                 tr("On 16 March the user reports a job change about three weeks earlier. The ledger estimates 23 February and revises its answer for 5 March. Trace replication-19-p10.",
                    "3 月 16 日，用户说约三周前换了工作。系统把生效日估为 2 月 23 日，进而修正了对 3 月 5 日雇主的判断。见 replication-19-p10。") + '</p>', 'timelines')


def design(tr) -> str:
    return block("03", tr("Protocol", "设计"), tr("Two samples of LedgerDial", "两组独立生成的 LedgerDial 对话"), f"""
        <p>{tr("Each sample has 60 synthetic English dialogues and eight attributes. The original 787 questions include pilot cases. We fixed the main comparisons before generating 784 new questions.", "两组各含 60 段英文合成对话，涵盖八类属性。原评测有 787 题，部分对话曾用于试跑。固定主比较后另生成 784 题做同分布复验。")}</p>
        <p class="annotation">{tr("Nine systems share Qwen3-4B-Instruct-2507 (4-bit). B3 freely selects add, update, delete or no change. Gemini 3.1 Flash-Lite grades answers. Stored states are checked directly.", "九种方法共用四位量化的 Qwen3-4B-Instruct-2507。B3 由模型自行选择增删改或保持。程序检查状态，Gemini 3.1 Flash-Lite 评判回答。")}</p>""")


def retention(d: dict, tr) -> str:
    sl, free = (d["methods"][m] for m in (SL, B3))
    matched, s, b = sl["matched_at_risk"], sl["matched_lost"], free["matched_lost"]
    return block("04", tr("Replication  ·  120 paired checks", "复验  ·  120 个干扰位置"),
                 tr("What survives a distraction?", "干扰后还剩多少正确事实？"),
                 '<p>' + tr("We check the same fact just before and after a recollection, hypothetical or remark about someone else.",
                            "在用户回忆往事、提出假设或转述他人情况的前后，检查同一属性的当前值。") +
                 '</p><figure>' + preservation(d["states"], tr) +
                 '<figcaption>' + tr("Correct active values, out of 120. The same distraction follows each method’s own history.",
                                     "纵轴为 120 个位置中活动值正确的个数。两种方法收到完全相同的用户消息。") + '</figcaption></figure>' +
                 '<p class="stat">' + tr(
                     f"Of the <b>{matched}</b> facts both stored correctly, Selective lost <b>{s}</b> and B3 lost <b class='orange'>{b}</b>.",
                     f"双方在干扰前都记对了 <b>{matched}</b> 处。干扰后，按需裁决的 Selective 丢失 <b>{s}</b> 处，B3 丢失 <b class='orange'>{b}</b> 处。") +
                 '</p>', "tone retention")


def accuracy(d: dict, tr) -> str:
    guided = d["instructions"]["qwen"]["a"]
    guided_ok = d["guided"]["ok"]
    phi = d["instructions"]["phi"]
    pairs = d["contrasts"]
    sl, b3 = d["methods"][SL], d["methods"][B3]
    rows = []
    for m, title, a, b in [
            ("fir", tr("Active fact error ↓", "活动事实错误率 ↓"), "false_invalidations", "fir_checks"),
            ("smr", tr("Stale misuse ↓", "过期误用率 ↓"), "stale_bad", "stale_n"),
            ("mur", tr("Missed update ↓", "更新错误率 ↓"), "missed_updates", "required_updates"),
            ("cfa", tr("Current fact ↑", "当前事实正确率 ↑"), "current_ok", "current_n"),
            ("overall", tr("All answers ↑", "总体正确率 ↑"), "ok", "n")]:
        c = pairs[SL, B3, m]
        rows.append([title, pct(sl, a, b), pct(b3, a, b), delta(c), ci(c)])
    tab = grid([tr("Measure", "指标"), "Selective", "B3", "Δ", "95% CI"], rows, bold=(0,1))
    return block("05", tr("Paired outcomes", "配对结果"),
                 tr("Stored state and final answers", "分别核查账本状态和最终回答"),
                 tab + '<p class="annotation">' + tr(
                     f"Differences are Selective minus B3 in percentage points. Intervals resample 60 whole dialogues 10,000 times. The two primary rates use {sl['fir_checks']:,} active checks and {sl['stale_n']} questions with an obsolete value.",
                     f"差值为 Selective 减去 B3，单位为百分点。区间按 60 段对话整簇重采样 10,000 次。前两个主要指标分别有 {sl['fir_checks']:,} 个检查点及 {sl['stale_n']} 道含过期值的问题。") +
                 '</p><p>' + tr(
                     f"Selective answered <b>{sl['ok']}/{sl['n']}</b> correctly, versus <b>{b3['ok']}</b> for B3, <b>{d['methods'][B4]['ok']}</b> for full context and <b>{d['methods']['rag']['ok']}</b> for retrieval.",
                     f"Selective 答对 <b>{sl['ok']}/{sl['n']}</b> 题，B3 <b>{b3['ok']}</b> 题，全文 <b>{d['methods'][B4]['ok']}</b> 题，检索 <b>{d['methods']['rag']['ok']}</b> 题。") +
                 '</p><p class="poster-only">' + tr(
                     f"Selective used an obsolete value <b>{sl['stale_bad']}</b> times and B3 did so <b>{b3['stale_bad']}</b> times. Their active-state error counts were <b>{sl['false_invalidations']}</b> and <b>{b3['false_invalidations']}</b>.",
                     f"过期误用为 <b>{sl['stale_bad']} 对 {b3['stale_bad']}</b> 次，活动事实出错 <b>{sl['false_invalidations']} 对 {b3['false_invalidations']}</b> 次。") +
                 '</p><p>' + tr(
                     f"Extra writing instructions raised B3 to <b>{guided_ok}</b> correct answers and cut Qwen’s state errors to <b>{guided}</b>. On Phi-4-mini they raised errors from {phi['b']} to {phi['a']}.",
                     f"只补充写入说明，B3 在 Qwen 上答对 <b>{guided_ok}</b> 题，活动错误降至 <b>{guided}</b> 次。换成 Phi-4-mini，同一说明却让错误从 {phi['b']} 升至 {phi['a']} 次。") + '</p>')


def budget(d: dict, tr) -> str:
    methods = d["methods"]
    peak, used = methods[ALWAYS]["write_calls"], methods[SL]["write_calls"]
    save = num((1 - used / peak) * 100)
    cells = []
    for m in (NEVER, SL, ALWAYS):
        n = methods[m]["write_calls"]
        color = "selected" if m == SL else ""
        cells.append(f'<span>{NAMES[m]}</span><div class="track {color}"><span style="width:{n/peak:.4%}"></span></div>'
                     f'<strong>{n:,}</strong>')
    return block("06", tr("Cost of review", "裁决开销"),
                 tr(f"{save}% fewer calls than Always", f"比全量裁决少调用 {save}%"),
                 '<p>' + tr("We compare reviewing no candidate, reviewing uncertain ones and reviewing every candidate.",
                            "比较从不裁决、仅对存疑候选裁决，以及复核全部候选这三种策略。") +
                 '</p><div class="trade">' + "".join(cells) + '</div><p>' +
                 tr(f"Selective saves <b>{peak-used}</b> calls versus Always and adds <b>{used-methods[NEVER]['write_calls']}</b> versus Never. Accuracy is {pct(methods[SL])} for Selective and {pct(methods[NEVER])} for Never.",
                    f"Selective 比 Always 少调用 <b>{peak-used}</b> 次，比 Never 多调用 <b>{used-methods[NEVER]['write_calls']}</b> 次。Selective 与 Never 的正确率分别为 {pct(methods[SL])} 和 {pct(methods[NEVER])}。") +
                 '</p><p class="poster-only annotation">' +
                 tr(f"The paired accuracy difference versus Never is {delta(d['contrasts'][SL,NEVER,'overall'],2)} points, with a 95% interval of {ci(d['contrasts'][SL,NEVER,'overall'],2)}.",
                    f"相对 Never，正确率配对差为 {delta(d['contrasts'][SL,NEVER,'overall'],2)} 个百分点，95% 区间为 {ci(d['contrasts'][SL,NEVER,'overall'],2)}。") + '</p>')


def wording(details: dict, tr) -> str:
    p = details["premises"]
    words = [(tr("M3 · original", "原始问句"), p["original"]), (tr("M3 · reworded", "改写后"), p["rephrased"]),
             (tr("Assisted", "加检索辅助"), p["assisted"])]
    rows = [[name, f"{m['routes']}/784", f"{m['both']}/78", f"{details['wording'][key]['num']}/784"]
            for (name, m), key in zip(words, (SL + "_original", SL, "assisted"), strict=True)]
    return block("07", tr("Language sensitivity", "表述敏感性"),
                 tr("The same facts in new words", "换个问法，能否识别正确前提？"),
                 '<p>' + tr("For each old premise, we also test a true one. The reader must reject one and support the other.",
                            "把问题中的过期前提换为正确值，再问一次。只有既能驳回旧前提又能认可正确前提，才算整组成功。") +
                 '</p>' + grid([tr("Reader", "读取器"), tr("Route", "解析正确"), tr("Both", "两项都对"), tr("Correct", "答对")], rows) +
                 '<p class="annotation">' +
                 tr("Route checks slot, intent and date. The Both column requires two correct premise checks. Correct counts final answers. Assistance uses BGE-M3 over 22 templates and checks stored values.",
                    "解析检查属性、意图和日期。最后一列统计最终答对数。辅助方法用 BGE-M3 检索 22 个已知模板，再核对账本各版本。") + '</p>')


def transfer(details: dict, tr) -> str:
    rows = []
    for label, m in ((tr("Raw retrieval", "原话检索"), "rag"), (tr("Open ledger", "开放账本"), "stateledger_open"),
                     (tr("Combined", "两者合用"), "hybrid"), (tr("All user text", "全部用户发言"), "all_user")):
        rows.append([label, f"{details['lme'][m]['num']}/78", num(details["stale"][m]["Overall"]) + "%"])
    return block("08", tr("Transfer", "外部检验"), tr("Beyond eight attributes", "超出八种预设属性后"),
                 grid([tr("Evidence", "证据"), "LongMemEval", "STALE"], rows) +
                 '<p class="annotation">' + tr(
                     "A separate adapter extracts free-form topics. LongMemEval uses selected knowledge-update sessions. STALE averages six type-by-task cells over 50 histories.",
                     "独立适配器从会话抽取开放主题。LongMemEval 使用已选出证据会话的知识更新题。STALE 取 50 个样例中六个类别与任务组合的宏平均。") + '</p>')


def references(tr) -> str:
    return tr("Sources", "来源") + "　 " + ' · '.join([
        '<a href="https://arxiv.org/abs/2504.19413">Chhikara et al. (2025), Mem0</a>',
        '<a href="https://arxiv.org/abs/2501.13956">Rasmussen et al. (2025), Zep</a>',
        '<a href="https://arxiv.org/abs/2410.10813">Wu et al. (2024), LongMemEval</a>',
        '<a href="https://arxiv.org/abs/2605.06527">Chao et al. (2026), STALE</a>'])


def scoreboard(d: dict, tr) -> str:
    rows = []
    for m, name in NAMES.items():
        r = d["methods"][m]
        rows.append([name, f"{r['ok']}/{r['n']}", pct(r), pct(r,"current_ok","current_n"),
                     pct(r,"stale_bad","stale_n"), pct(r,"pro_bad","pro_n"), f"{r['write_calls']:,}"])
    return block("05B", tr("Nine methods", "九种方法"), tr("The replication in full", "复验全部方法"),
                 grid([tr("Method", "方法"), tr("Correct", "答对"), "Acc.", "CFA", "SMR", "PRO", "W"], rows, bold=(7,)) +
                 '<p class="annotation">' + tr(
                     "CFA measures current facts. SMR counts stale endorsements among probes with stale references. PRO restricts SMR to correction and withdrawal probes. W counts write requests, including embedding batches.",
                     "CFA 衡量当前事实正确率。SMR 是带过期线索题目的误用率。PRO 限定在纠错与撤回题中。W 为写入请求数，含向量批次。") + '</p>')


def evidence_detail(d: dict, tr) -> str:
    pairs, m = d["contrasts"], d["methods"]
    sl = m[SL]
    notes = tr(f"Among {sl['source_checks']:,} correctly stored active values, {sl['source_matches']:,} also match the source turn. Across all {sl['fir_checks']:,} checks, the joint rate is {pct(sl,'source_matches','fir_checks')}.",
               f"在 {sl['source_checks']:,} 个活动值正确的检查点中，有 {sl['source_matches']:,} 个同时命中来源轮次。计入所有 {sl['fir_checks']:,} 个检查点，联合匹配率为 {pct(sl,'source_matches','fir_checks')}。")
    rows = []
    for other in (NEVER, ALWAYS):
        c = pairs[SL,other,"overall"]
        rows.append([f"Selective − {NAMES[other]}", delta(c,2), ci(c,2), c["nonzero"], num(c["p"],4)])
    tab = grid([tr("Contrast", "比较"), "Δ", "95% CI", tr("Nonzero", "净差非零"), "p"], rows)
    return block("06B", tr("Evidence and uncertainty", "来源与不确定性"),
                 tr("Is extra review worthwhile?", "额外复核值得吗？"), tab +
                 '<p class="annotation">' + tr(
                     "Accuracy differences in percentage points, with the number of non-tied histories and two-sided exact label-exchange probabilities. The study specified no equivalence margin.",
                     "正确率差值以百分点计，另列净差非零的对话数和双侧精确标签交换概率。实验未预先设置等效界值。") +
                 '</p><p>' + notes + '</p>')


def page(title: str, subtitle: str, parts: list, i: int, tr) -> str:
    return f"""<article class="sheet"><header><div class="line">
      <div class="above">StateLedger　 /　 AIMS5701　 /　 XJ10</div>
      <div class="authors">XIAO Ranyu　·　WANG Hanwei</div></div>
      <h1>{title}</h1><p>{subtitle}</p></header>
      <main>{''.join(parts)}</main>
      <footer><span>{tr("Team 56　 ·　 Research summary", "第 56 组　 ·　 研究摘要")}</span><span>{i} / 4</span></footer></article>"""


def handout(d: dict, details: dict, tr) -> str:
    one = page(tr("When should an agent revise a fact?", "智能体何时应该改写一条事实？"),
               tr("StateLedger manages current and past versions of facts in conversation.", "StateLedger 在多轮对话中记录当前值与历史版本。"),
               [problem(tr), method(tr), design(tr)], 1, tr)
    two = page(tr("A fact can be known and then lost", "曾经记对的事实也会丢失"),
               tr("We separate initial coverage from subsequent losses.", "把既有缺失和干扰引发的新增损失分开。"),
               [retention(d, tr), accuracy(d, tr)], 2, tr)
    three = page(tr("What does review cost?", "额外复核的成本和收益"),
                 tr("The comparison uses the same questions and the same generation model.", "对比使用完全相同的问题和生成模型。"),
                 [scoreboard(d, tr), budget(d, tr), evidence_detail(d, tr)], 3, tr)
    start = details["phi"]["paired"]["start_llm_free"]
    extra = block("09", tr("Interpretation", "解释"), tr("Limits of the evidence", "证据的适用范围"),
                  '<p>' + tr(
                     f"With Phi-4-mini, first-write errors fall from {start['b']} for B3 to {start['a']} for Selective over {start['den']} versions. Only writing was tested on Phi.",
                     f"换用 Phi-4-mini 只测写入。在 {start['den']} 个版本中，B3 初次记错 {start['b']} 个，Selective 初次记错 {start['a']} 个。") +
                  '</p><p>' + tr("The two samples share an English generator, attributes and question families. Some original histories informed development. The replication tests the same distribution. Automatic judging and AI-assisted audits still require independent human validation.",
                             "两组数据共享英文生成器、属性和问题家族。原评测有部分对话在开发时试跑过。复验检验同一分布下的重复性。自动判分与 AI 辅助复核仍需独立人工验证。") +
                  '</p><p class="source">' + references(tr) + '</p>')
    four = page(tr("What changes outside the templates?", "离开原问句模板后"),
                tr("Question rewording and transfer probe different limitations.", "问题改写和外部迁移分别检验不同局限。"),
                [wording(details, tr), transfer(details, tr), extra], 4, tr)
    return one + two + three + four


def landscape(d: dict, details: dict, tr) -> str:
    title = tr("When should a conversational agent revise a fact?", "对话智能体何时应该改写一条事实？")
    claim = tr("With Qwen, StateLedger protects known facts against later distractions. Most of its state errors begin at first mention.",
               "在 Qwen 上，StateLedger 更能保住干扰前已经记对的事实。它的活动事实错误主要源于第一次写入。")
    end = tr("A gain on short, synthetic dialogues does not establish reliable memory for open-ended conversations.",
             "短篇合成对话中的收益只能支持受控条件下的结论。开放对话仍需分别验证抽取、检索与证据使用。")
    return f"""<article class="sheet"><header><div class="line">
       <div class="above">AIMS5701　 /　 XJ10　 /　 {tr("Agent memory updates", "智能体记忆更新")}</div>
       <div class="authors">XIAO Ranyu　 ·　 WANG Hanwei　　 /　　 {tr("Team 56", "第 56 组")}</div>
       </div><div class="title"><h1>StateLedger</h1><strong>{title}</strong></div><p>{claim}</p></header>
       <main class="columns">
        <div class="column">{problem(tr)}{method(tr)}{design(tr)}</div>
        <div class="column">{retention(d,tr)}{accuracy(d,tr)}</div>
        <div class="column">{budget(d,tr)}{wording(details,tr)}{transfer(details,tr)}</div>
       </main><footer><div class="line"><div class="lead">{end}</div>
       <div class="source">{tr("Research report", "配套研究报告")}　 /　 docs/report/</div></div>
       <p>{references(tr)}</p></footer></article>"""


def document(d: dict, details: dict, language: str, size: str) -> str:
    def tr(en, cn):
        return cn if language == "zh" else en
    page_size = "841mm 594mm" if size == "a1" else "210mm 297mm"
    body = (landscape if size == "a1" else handout)(d, details, tr)
    return f"""<!DOCTYPE html>
<html lang="{language}"><head><meta charset="utf-8">
<title>StateLedger — {tr("Agent memory updates", "对话智能体的记忆更新")}</title>
<style>@page {{ size:{page_size}; margin:0; }}
{(POSTER / "print.css").read_text()}</style></head><body class="{size}">{body}</body></html>
"""


def main(default: str = "a1"):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("a1", "a4"), default=default)
    args = parser.parse_args()
    d = read_study(EVIDENCE, "replication")
    policy = json.loads((EVIDENCE / "policy.json").read_text())["result"]
    d["instructions"] = {k: policy[k]["effects"]["fir_policy"] for k in ("qwen", "phi")}
    def scores(name):
        return json.loads((EVIDENCE / f"{name}-scores.json").read_text())
    d["guided"] = policy["qa"]["totals"]["policy"]
    phrasing = scores("wording")
    details = dict(premises=phrasing["premises"], wording=phrasing["all"]["methods"],
                   lme=scores("lme")["all"]["methods"],
                   stale=scores("stale")["official"], phi=scores("phi")["phi"])
    for lang in ("en", "zh"):
        stem = "stateledger" + ("_a4" if args.format == "a4" else "") + ("_zh" if lang == "zh" else "")
        file = POSTER / f"{stem}.html"
        file.write_text(document(d, details, lang, args.format), encoding="utf-8")
        print(file)


if __name__ == "__main__":
    main()
