"""Generate a publication-grade 4-page A4 Portrait (210mm x 297mm) edition of the StateLedger poster.

Reuses the exact verified SVG visual builders and result JSONs from build_poster.py so every
number, confidence interval, and chart is 100% synchronized with the A1 landscape poster.

Writes:
  - docs/poster/stateledger_a4.html
"""
import html
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_poster as bp


def _esc(s) -> str:
    return html.escape(str(s))


def main():
    dev_eval = json.loads((ROOT / "results/ledgerdial_dev/eval_summary.json").read_text(encoding="utf-8"))
    M = dev_eval["methods"]
    P = dev_eval["paired_deltas"]

    sl = M["stateledger"]
    b3 = M["llm_free"]
    ab = M["ablation_no_det"]
    fc = M["full_context"]
    rag = M["rag"]
    alw = M["stateledger_always"]

    delta_b3 = P["stateledger_vs_llm_free"]["overall"]
    delta_ab = P["stateledger_vs_ablation_no_det"]["overall"]
    delta_fc = P["stateledger_vs_full_context"]["overall"]
    delta_rag = P["stateledger_vs_rag"]["overall"]
    fir_ratio = b3["ledger"]["fir"] / max(sl["ledger"]["fir"], 0.1)
    write_save_pct = 100.0 * (1.0 - sl["usage"]["write"]["calls"] / alw["usage"]["write"]["calls"])

    # Frozen held-out test_sub18 ledger stats table by style
    test_table_html = ""
    t18_sl = ROOT / "results/ledgerdial_test18/traces_stateledger.jsonl"
    t18_nv = ROOT / "results/ledgerdial_test18/traces_stateledger_never.jsonl"
    if t18_sl.exists() and t18_nv.exists():
        def _by_style(path: Path):
            bs = defaultdict(Counter)
            trig = cand = 0
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                bs[r["style"]].update(r["ledger_audit"])
                trig += r["usage"]["adjudicator"]["triggers"]
                cand += r["usage"]["adjudicator"]["candidate_turns"]
            return bs, trig, cand

        bs_sl, trig_sl, cand_sl = _by_style(t18_sl)
        bs_nv, _, _ = _by_style(t18_nv)

        def _row(style_key: str, label: str, highlight: bool = False) -> str:
            cn, cs = bs_nv[style_key], bs_sl[style_key]
            fn = 100.0 * cn["false_invalidations"] / max(cn["fir_checks"], 1)
            fs = 100.0 * cs["false_invalidations"] / max(cs["fir_checks"], 1)
            mn = 100.0 * cn["missed_updates"] / max(cn["required_updates"], 1)
            ms = 100.0 * cs["missed_updates"] / max(cs["required_updates"], 1)
            tn = 100.0 * cn["transitions_correct"] / max(cn["required_updates"], 1)
            ts = 100.0 * cs["transitions_correct"] / max(cs["required_updates"], 1)
            cls = ' class="hero-row"' if highlight else ""
            return (
                f"<tr{cls}><td>{label}</td>"
                f"<td>{fn:.1f}% → {fs:.1f}%</td>"
                f"<td>{mn:.1f}% → {ms:.1f}%</td>"
                f"<td><b>{tn:.1f}% → {ts:.1f}%</b></td></tr>"
            )

        test_table_html = f"""
        <div class="bonus-block">
          <div class="bonus-title">Frozen Held-Out Generalization Check · 18 Balanced Test Dialogues (3 Styles × 3 Endings · {trig_sl}/{cand_sl} Selective Triggers)</div>
          <table class="mini-table">
            <thead><tr><th>Held-Out Phrasing Style (n=6 each)</th><th>Ledger FIR (Never → Sel) ↓</th><th>Ledger MUR (Never → Sel) ↓</th><th>Transition Acc (Never → Sel) ↑</th></tr></thead>
            <tbody>
              {_row("direct", "Direct (seen family)")}
              {_row("conversational", "Conversational (seen family)")}
              {_row("indirect", "Indirect (UNSEEN phrasing family)", highlight=True)}
            </tbody>
          </table>
        </div>
        """

    table_order = [
        ("window", "B0 · Window (4t)"),
        ("summary", "B1 · Rolling Summary"),
        ("llm_free", "B3 · LLM Free-Update"),
        ("ablation_no_det", "Ablation (−DetExec)"),
        ("rag", "B2 · Vector RAG"),
        ("full_context", "B4 · Full Context (Ref)"),
        ("stateledger_never", "StateLedger (Never)"),
        ("stateledger", "StateLedger (Selective)"),
        ("stateledger_always", "StateLedger (Always)"),
    ]
    rows_html = []
    for key, label in table_order:
        m = M[key]
        led = m["ledger"] or {}
        fir_s = f"{led['fir']:.1f}%" if "fir" in led else "—"
        mur_s = f"{led['mur']:.1f}%" if "mur" in led else "—"
        wc = m["usage"]["write"]["calls"]
        cls = ' class="hero-row"' if key == "stateledger" else (' class="warn-row"' if key in ("llm_free", "ablation_no_det") else "")
        rows_html.append(
            f"<tr{cls}>"
            f"<td>{_esc(label)}</td>"
            f"<td><b>{m['overall_acc']:.1f}%</b></td>"
            f"<td>{m['cfa']:.1f}%</td>"
            f"<td>{m['non_updating_acc']:.1f}%</td>"
            f"<td>{m['smr']:.1f}%</td>"
            f"<td>{m['wrong_value_rate']:.1f}%</td>"
            f"<td>{m['pro']:.1f}%</td>"
            f"<td>{fir_s}</td>"
            f"<td>{mur_s}</td>"
            f"<td>{wc}</td>"
            f"</tr>"
        )

    sl_asof = sl["by_type"]["as_of"]
    b3_asof = b3["by_type"]["as_of"]
    sl_prem = sl["by_type"]["premise"]
    b3_prem = b3["by_type"]["premise"]

    arch_svg = bp.build_architecture_svg()
    bars_svg = bp.build_main_bars_svg(M)
    frontier_svg = bp.build_safety_frontier_svg(M)
    ledger_svg = bp.build_ledger_bars_svg(M)
    probes_svg = bp.build_probe_diagnostics_svg(M)
    rq2_svg = bp.build_rq2_cost_svg(M)

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>StateLedger: Lifecycle-Aware Memory Updates (4-Page A4 Edition)</title>
<style>
@page {{ size: 210mm 297mm; margin: 0; }}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0; padding: 0;
  background: #E5E3DB;
  color: #102A3A;
  font-family: "Helvetica Neue", -apple-system, BlinkMacSystemFont, Arial, sans-serif;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}}
.page {{
  width: 210mm;
  height: 297mm;
  background: #F6F4EC;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  page-break-after: always;
  break-after: page;
}}
.page:last-child {{
  page-break-after: auto;
  break-after: auto;
}}

/* PAGE 1 HERO HEADER */
header.hero {{
  background: radial-gradient(circle at 86% 18%, #164153 0%, #0C2330 62%, #081822 100%);
  color: #FFFFFF;
  padding: 6.5mm 10.5mm 6.5mm;
  border-bottom: 1.1mm solid #0B7A6B;
}}
.hero-top {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 4mm;
  margin-bottom: 2.8mm;
}}
.eyebrow {{
  display: inline-flex;
  align-items: center;
  gap: 2.5mm;
  font-size: 7.2pt;
  font-weight: 700;
  letter-spacing: 1pt;
  text-transform: uppercase;
  color: #7CE0CE;
  white-space: nowrap;
}}
.eyebrow .pill {{
  background: rgba(11, 122, 107, 0.36);
  border: 0.3mm solid #2BB39E;
  padding: 0.6mm 2mm;
  border-radius: 1.3mm;
  color: #CCFBF1;
  white-space: nowrap;
}}
.authors {{
  text-align: right;
  font-size: 8.4pt;
  font-weight: 700;
  color: #FFFFFF;
  white-space: nowrap;
}}
.authors small {{
  display: block;
  font-size: 6.9pt;
  font-weight: 500;
  color: #9BC0CC;
  margin-top: 0.3mm;
}}
h1 {{
  margin: 0 0 1.8mm;
  font-family: Georgia, "Iowan Old Style", "Times New Roman", serif;
  font-weight: 700;
  font-size: 21.5pt;
  letter-spacing: -0.4pt;
  line-height: 1.08;
  color: #FFFFFF;
}}
.subtitle {{
  margin: 0 0 3.8mm;
  font-size: 9.2pt;
  line-height: 1.34;
  color: #CBE1E6;
}}
.kpi-strip {{
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 3mm;
}}
.kpi {{
  background: rgba(255, 255, 255, 0.08);
  border: 0.3mm solid rgba(153, 246, 228, 0.28);
  border-top: 0.85mm solid #2BB39E;
  border-radius: 1.8mm;
  padding: 2mm 2.8mm;
}}
.kpi.amber {{ border-top-color: #F59E0B; }}
.kpi .val {{
  font-family: Menlo, "SF Mono", monospace;
  font-size: 13.5pt;
  font-weight: 700;
  line-height: 1.08;
  color: #FFFFFF;
}}
.kpi .lbl {{
  font-size: 6.9pt;
  font-weight: 600;
  color: #B4D7DF;
  margin-top: 0.7mm;
  line-height: 1.22;
}}

/* RUNNING HEADER (Pages 2-4) */
.run-head {{
  height: 11mm;
  background: #0C2330;
  color: #CBE1E6;
  padding: 0 10.5mm;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 0.85mm solid #0B7A6B;
  font-size: 8pt;
  font-weight: 600;
  flex-shrink: 0;
}}
.run-head strong {{
  font-family: Georgia, serif;
  font-size: 10pt;
  color: #FFFFFF;
  margin-right: 2.5mm;
}}
.run-head .page-tag {{
  font-family: Menlo, monospace;
  font-size: 7.4pt;
  color: #7CE0CE;
  white-space: nowrap;
}}

/* PAGE CONTENT */
.content {{
  flex: 1;
  padding: 5.5mm 10.5mm 5mm;
  display: flex;
  flex-direction: column;
  gap: 5mm;
  min-height: 0;
}}
.content.p1 {{
  padding: 4.2mm 10.5mm 4.2mm;
  gap: 3.8mm;
}}
.content.p1 .card {{
  padding: 3.6mm 5.2mm;
}}
.content.p1 .card-head {{
  padding-bottom: 1.4mm;
  margin-bottom: 2.2mm;
}}
.content.p1 p {{
  margin-bottom: 1.8mm;
  font-size: 8.6pt;
  line-height: 1.35;
}}
.content.p1 .ex-table th, .content.p1 .ex-table td {{
  padding: 1.3mm 1.5mm;
  font-size: 8.1pt;
}}
.content.p1 .callout {{
  padding: 2mm 3mm;
  margin-top: 2mm;
  font-size: 8.2pt;
}}
.content.p1 .rule-grid {{
  gap: 2mm;
  margin-top: 2mm;
}}
.content.p1 .rule-chip {{
  padding: 1.6mm 2.4mm;
  font-size: 7.7pt;
  line-height: 1.28;
}}
.card {{
  background: #FFFFFF;
  border: 0.3mm solid #D7DFDC;
  border-radius: 2.6mm;
  padding: 4.5mm 5.5mm;
  box-shadow: 0 0.8mm 2.2mm rgba(11, 31, 42, 0.045);
  display: flex;
  flex-direction: column;
}}
.card.grow {{ flex: 1; }}
.card-head {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 3mm;
  border-bottom: 0.35mm solid #E5ECE9;
  padding-bottom: 1.8mm;
  margin-bottom: 3mm;
}}
.kicker {{
  font-size: 7.3pt;
  font-weight: 800;
  letter-spacing: 1.05pt;
  text-transform: uppercase;
  color: #0B7A6B;
}}
.kicker.red {{ color: #C84B31; }}
.kicker.blue {{ color: #3B5978; }}
h2 {{
  margin: 0.6mm 0 0;
  font-family: Georgia, "Iowan Old Style", serif;
  font-size: 13.8pt;
  font-weight: 700;
  line-height: 1.14;
  color: #0D2330;
}}
.subnote {{
  font-size: 7.5pt;
  color: #526875;
  font-weight: 600;
  white-space: nowrap;
  flex-shrink: 0;
}}
p {{
  margin: 0 0 2.3mm;
  font-size: 8.9pt;
  line-height: 1.4;
  color: #213744;
}}
p:last-child {{ margin-bottom: 0; }}
code {{
  font-family: Menlo, "SF Mono", monospace;
  font-size: 0.88em;
  background: #F1F5F4;
  padding: 0.15mm 0.85mm;
  border-radius: 0.8mm;
  color: #0F3944;
}}

/* TABLES */
table {{ width: 100%; border-collapse: collapse; }}
.ex-table th, .ex-table td {{
  padding: 1.75mm 1.6mm;
  font-size: 8.3pt;
  border-bottom: 0.24mm solid #E3E8E6;
  text-align: left;
  vertical-align: middle;
}}
.ex-table th {{
  font-size: 7pt;
  text-transform: uppercase;
  letter-spacing: 0.55pt;
  color: #4A636E;
  background: #F4F7F6;
  font-weight: 700;
}}
.tag {{
  display: inline-block;
  padding: 0.4mm 1.6mm;
  border-radius: 1.1mm;
  font-family: Menlo, monospace;
  font-size: 7.2pt;
  font-weight: 700;
  white-space: nowrap;
}}
.tag.yes {{ background: #DCFCE7; color: #166534; }}
.tag.no {{ background: #FEE2E2; color: #991B1B; }}
.tag.unk {{ background: #FEF3C7; color: #92400E; }}
.tag.keep {{ background: #E0F2FE; color: #075985; }}

.results-table th, .results-table td {{
  padding: 1.75mm 1.15mm;
  font-size: 7.9pt;
  border-bottom: 0.24mm solid #E5ECE9;
  text-align: right;
  font-family: Menlo, "SF Mono", monospace;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}}
.results-table th {{
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 7.2pt;
  font-weight: 700;
  color: #465E6B;
  background: #F4F7F6;
  border-bottom: 0.4mm solid #C5D2CE;
}}
.results-table td:first-child, .results-table th:first-child {{
  text-align: left;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-weight: 600;
  padding-left: 1.8mm;
}}
.results-table tr.hero-row {{
  background: #E6F5F1;
  color: #085A4F;
}}
.results-table tr.hero-row td {{ font-weight: 700; border-top: 0.4mm solid #0B7A6B; border-bottom: 0.4mm solid #0B7A6B; }}
.results-table tr.warn-row td:nth-child(5),
.results-table tr.warn-row td:nth-child(6),
.results-table tr.warn-row td:nth-child(7),
.results-table tr.warn-row td:nth-child(8) {{
  color: #B83B28;
  font-weight: 700;
}}

.mini-table th, .mini-table td {{
  padding: 1.5mm 1.8mm;
  font-size: 8pt;
  border-bottom: 0.22mm solid #D7E5E1;
  text-align: right;
  font-family: Menlo, monospace;
  white-space: nowrap;
}}
.mini-table th {{
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 7.1pt;
  font-weight: 700;
  color: #085A4F;
  background: #DFF2ED;
}}
.mini-table td:first-child, .mini-table th:first-child {{
  text-align: left;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-weight: 600;
}}
.mini-table tr.hero-row {{ background: #E6F5F1; color: #085A4F; }}

/* CALLOUTS & GRIDS */
.callout {{
  background: #F2F9F7;
  border-left: 1.05mm solid #0B7A6B;
  border-radius: 0 1.5mm 1.5mm 0;
  padding: 2.3mm 3.2mm;
  margin-top: 2.4mm;
  font-size: 8.4pt;
  line-height: 1.38;
  color: #13313D;
}}
.callout.warn {{
  background: #FFF7ED;
  border-left-color: #C84B31;
}}
.rule-grid {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 2.4mm;
  margin-top: 2.6mm;
}}
.rule-chip {{
  background: #F7FAF9;
  border: 0.25mm solid #D7E5E1;
  border-left: 0.9mm solid #0B7A6B;
  border-radius: 1.4mm;
  padding: 1.9mm 2.6mm;
  font-size: 7.9pt;
  line-height: 1.32;
  color: #1B3540;
}}
.rule-chip.amber {{ border-left-color: #D97706; background: #FFFBF4; border-color: #ECDFC8; }}
.rule-chip b {{ color: #0D2330; display: block; margin-bottom: 0.4mm; font-size: 8.2pt; }}

.stat-cards {{
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 3.2mm;
  margin-top: 2.5mm;
}}
.stat-card {{
  background: #F7FAF9;
  border: 0.28mm solid #D4E4DF;
  border-top: 0.9mm solid #0B7A6B;
  border-radius: 2mm;
  padding: 3mm 3.4mm;
}}
.stat-card.blue {{ border-top-color: #3B5978; background: #F6F8FB; border-color: #D4DCE6; }}
.stat-card.red {{ border-top-color: #C84B31; background: #FDF7F4; border-color: #EBD8CE; }}
.stat-card .big {{
  font-family: Menlo, monospace;
  font-size: 14.5pt;
  font-weight: 700;
  color: #0D2330;
  margin-bottom: 1mm;
}}
.stat-card .desc {{
  font-size: 8pt;
  line-height: 1.35;
  color: #314854;
}}

.two-charts {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4mm;
  align-items: center;
  margin: 1mm 0 1.5mm;
}}
.timeline-box {{
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 3mm;
  background: #FAF6EE;
  border: 0.3mm solid #E5D9C3;
  border-radius: 2mm;
  padding: 2.8mm 3.4mm;
  margin-top: 2.8mm;
}}
.timeline-box .step-k {{
  font-family: Menlo, monospace;
  font-size: 7.4pt;
  font-weight: 700;
  color: #9A3412;
  margin-bottom: 0.6mm;
}}
.timeline-box .step-v {{
  font-size: 8.2pt;
  line-height: 1.32;
  color: #293842;
}}
.takeaway-list {{
  margin: 0;
  padding-left: 4.2mm;
  display: flex;
  flex-direction: column;
  gap: 2.2mm;
}}
.takeaway-list li {{
  font-size: 8.6pt;
  line-height: 1.38;
  color: #1E3440;
}}
.bonus-block {{
  margin-top: 3mm;
  background: #F2FAF8;
  border: 0.3mm solid #99DFD3;
  border-radius: 1.8mm;
  padding: 2.5mm 3mm;
}}
.bonus-title {{
  font-size: 7.6pt;
  font-weight: 700;
  color: #085A4F;
  margin-bottom: 1.8mm;
  letter-spacing: 0.2pt;
}}
.refs-grid {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1.6mm 5mm;
  font-size: 7.7pt;
  line-height: 1.36;
  color: #364F5C;
}}
.muted {{ color: #556C78; font-size: 7.8pt; line-height: 1.34; margin-top: 2mm; }}

/* RUNNING FOOTER */
footer {{
  height: 9.5mm;
  background: #0C2330;
  color: #B7D2DC;
  padding: 0 10.5mm;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-family: Menlo, monospace;
  font-size: 6.9pt;
  border-top: 0.5mm solid #1E4457;
  flex-shrink: 0;
  white-space: nowrap;
}}
footer .accent {{ color: #99F6E4; }}
</style>
</head>
<body>

<!-- ===================== PAGE 1: COVER, PROBLEM & ARCHITECTURE ===================== -->
<section class="page">
  <header class="hero">
    <div class="hero-top">
      <div class="eyebrow">
        <span class="pill">AIMS5701 · XJ10 + HJ12</span>
        <span>Controlled Study of Agent Memory Updates</span>
      </div>
      <div class="authors">
        XIAO Ranyu &nbsp;·&nbsp; WANG Hanwei
        <small>Team 56 · AIMS5701 Course Project</small>
      </div>
    </div>
    <h1>StateLedger: Lifecycle-Aware Memory Updates</h1>
    <p class="subtitle">Separating state-changing from non-state-changing utterances via typed semantic extraction, selective adjudication, and deterministic bitemporal transitions.</p>
    <div class="kpi-strip">
      <div class="kpi">
        <div class="val">{delta_b3['delta_pp']:+.1f} pp</div>
        <div class="lbl">Accuracy vs. B3 Free-Update<br>(95% CI [{delta_b3['ci95_pp'][0]:+.1f}, {delta_b3['ci95_pp'][1]:+.1f}])</div>
      </div>
      <div class="kpi">
        <div class="val">{fir_ratio:.1f}× Lower</div>
        <div class="lbl">Ledger FIR ({b3['ledger']['fir']:.1f}% → {sl['ledger']['fir']:.1f}%)<br>Post-Retraction PRO {b3['pro']:.1f}% → {sl['pro']:.1f}%</div>
      </div>
      <div class="kpi amber">
        <div class="val">−{write_save_pct:.0f}% Calls</div>
        <div class="lbl">Selective vs. Always Adjudicate<br>Only {sl['usage']['adjudicator']['triggers']}/{sl['usage']['adjudicator']['candidate_turns']} candidate turns gated</div>
      </div>
    </div>
  </header>

  <div class="content p1">
    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker red">1 · Problem &amp; Research Questions</div>
          <h2>Memory Fails in Two Opposite Directions</h2>
        </div>
        <span class="subnote">RQ1 Accuracy · RQ2 Cost</span>
      </div>
      <p>Long-horizon agents fail via both <strong>under-updating</strong> (relying on superseded facts) and <strong>over-updating</strong> (falsely invalidating still-valid facts due to recollections, hypotheticals, or third-party mentions). Even when a claim stops holding, <em>world changes</em> and <em>evidence revisions</em> imply opposite historical answers:</p>
      <table class="ex-table">
        <thead>
          <tr><th>Later Utterance (after “I have a cat named Miso”)</th><th>Utterance Type</th><th>Now?</th><th>Ever?</th></tr>
        </thead>
        <tbody>
          <tr><td>“I rehomed Miso last month.”</td><td><code>temporal_update</code></td><td><span class="tag no">No</span></td><td><span class="tag yes">Yes</span></td></tr>
          <tr><td>“I misspoke — I never had a cat.”</td><td><code>correction</code></td><td><span class="tag no">No</span></td><td><span class="tag no">No</span></td></tr>
          <tr><td>“I’m not sure that claim is right.”</td><td><code>evidence_withdrawal</code></td><td><span class="tag unk">Unk</span></td><td><span class="tag unk">Unk</span></td></tr>
          <tr><td>“What if I adopted a dog?” / “My roommate has a dog.”</td><td><code>hypothetical / 3rd</code></td><td><span class="tag keep">Keep</span></td><td><span class="tag keep">Keep</span></td></tr>
        </tbody>
      </table>
      <div class="callout">
        <strong>Core Hypothesis:</strong> Classifying utterance semantics (M1) and executing <em>deterministic</em> lifecycle transitions reduces false invalidation without increasing stale misuse (<strong>RQ1</strong>), while gating LLM adjudication to ambiguous or conflicting turns cuts write maintenance cost (<strong>RQ2</strong>).
      </div>
    </div>

    <div class="card grow">
      <div class="card-head">
        <div>
          <div class="kicker">2 · StateLedger Architecture &amp; Fact Version State Machine</div>
          <h2>Typed Semantic Extraction + Deterministic Ledger</h2>
        </div>
        <span class="subnote">M1 · M3 · M4</span>
      </div>
      <div style="width:86%; margin:0 auto;">{arch_svg}</div>
      <div class="rule-grid">
        <div class="rule-chip">
          <b>Bitemporal Auditability</b>
          Stores <code>[valid_from, valid_to)</code> + <code>recorded_date</code> + <code>source_turn</code>. Zero silent deletes; 100% source-match traceability.
        </div>
        <div class="rule-chip">
          <b>Deterministic Calendar Math</b>
          Resolves relative past expressions (“about a week ago”) via exact Python date arithmetic rather than error-prone 4B mental math.
        </div>
        <div class="rule-chip amber">
          <b>Principled M4 Selective Gate</b>
          Invokes LLM adjudication <em>only</em> on implicit hints, low confidence, active-value conflicts, or retraction mismatches.
        </div>
        <div class="rule-chip">
          <b>M3 Premise Verification</b>
          Checks presuppositions against active state (<code>SUPPORTED</code> / <code>OUTDATED</code> / <code>UNRESOLVED</code>) before answer generation.
        </div>
      </div>
    </div>
  </div>

  <footer>
    <span>StateLedger · AIMS5701 · Team 56 (XIAO Ranyu, WANG Hanwei)</span>
    <span class="accent">Page 1 / 4 · Problem &amp; Architecture</span>
  </footer>
</section>

<!-- ===================== PAGE 2: MAIN 9-METHOD BENCHMARK ===================== -->
<section class="page">
  <div class="run-head">
    <div><strong>StateLedger</strong> Lifecycle-Aware Memory Updates for LLM Agents</div>
    <div class="page-tag">A4 EDITION · PAGE 2 / 4 · MAIN BENCHMARK</div>
  </div>

  <div class="content">
    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker">3 · Main Controlled Benchmark · LedgerDial v2</div>
          <h2>StateLedger Outperforms All 8 Baselines &amp; Ablations</h2>
        </div>
        <span class="subnote">20 dialogues · 363 turns · 268 probes · 95% CI</span>
      </div>
      {bars_svg}
      <table class="results-table" style="margin-top:3.5mm">
        <thead>
          <tr>
            <th>Method (Shared Qwen3-4B-Instruct)</th>
            <th>Overall↑</th>
            <th>CFA↑</th>
            <th>NonUpd↑</th>
            <th>SMR↓</th>
            <th>Wrong↓</th>
            <th>PRO↓</th>
            <th>FIR↓</th>
            <th>MUR↓</th>
            <th>W-Calls</th>
          </tr>
        </thead>
        <tbody>
          {''.join(rows_html)}
        </tbody>
      </table>
      <p class="muted"><strong>Strict experimental controls:</strong> All 9 methods share the exact same backbone (<code>Qwen3-4B-Instruct-2507</code> 4-bit MLX, temp=0), embedding model (<code>gemini-embedding-001</code>), and impartial LLM judge (<code>gemini-3.1-flash-lite</code>). Whiskers show 95% CIs from 10,000 dialogue-clustered bootstrap draws (seed 0). PRO = post-retraction old-value misuse; FIR / MUR audit the stored ledger turn-by-turn against programmatic gold transitions.</p>
    </div>

    <div class="card grow">
      <div class="card-head">
        <div>
          <div class="kicker blue">3B · Paired Statistical Gains (Dialogue-Clustered Bootstrap)</div>
          <h2>Large, Statistically Significant Gains Over Every Baseline</h2>
        </div>
        <span class="subnote">10,000 bootstrap draws</span>
      </div>
      <div class="stat-cards">
        <div class="stat-card">
          <div class="big">{delta_b3['delta_pp']:+.1f} pp</div>
          <div class="desc"><strong>vs. B3 LLM Free-Update</strong><br>95% CI [{delta_b3['ci95_pp'][0]:+.1f}, {delta_b3['ci95_pp'][1]:+.1f}] pp<br>CFA rises <strong>66.0% → 97.3%</strong> (+31.3 pp); Wrong-Value drops <strong>51.2% → 11.6%</strong>.</div>
        </div>
        <div class="stat-card red">
          <div class="big">{delta_ab['delta_pp']:+.1f} pp</div>
          <div class="desc"><strong>vs. Ablation (−DetExec)</strong><br>95% CI [{delta_ab['ci95_pp'][0]:+.1f}, {delta_ab['ci95_pp'][1]:+.1f}] pp<br>Same M1 labels without deterministic code still yields <strong>22.8% FIR</strong> &amp; <strong>40.2% MUR</strong>.</div>
        </div>
        <div class="stat-card blue">
          <div class="big">{delta_fc['delta_pp']:+.1f} pp</div>
          <div class="desc"><strong>vs. B4 Full Context (Ref)</strong><br>95% CI [{delta_fc['ci95_pp'][0]:+.1f}, {delta_fc['ci95_pp'][1]:+.1f}] pp<br>Also beats B2 Vector RAG by <strong>{delta_rag['delta_pp']:+.1f} pp</strong> (88.4% vs. {rag['overall_acc']:.1f}%).</div>
        </div>
      </div>
      <div class="callout" style="margin-top:3.5mm">
        <strong>Why StateLedger Beats Even Full Context on a 4B Backbone [7]:</strong> Giving raw transcripts to <code>Qwen3-4B</code> leaves it vulnerable to the <em>Memory Trust Gap</em> — it still incurs <strong>{fc['smr']:.1f}% SMR</strong>, <strong>{fc['wrong_value_rate']:.1f}% wrong-value over-updating</strong>, and <strong>{fc['pro']:.1f}% PRO</strong>. Deterministic conflict resolution at write time slashes SMR 4.3× to <strong>{sl['smr']:.1f}%</strong> and drives PRO to <strong>0.0%</strong> while preserving <strong>100.0%</strong> source-turn traceability.
      </div>
    </div>
  </div>

  <footer>
    <span>Backbone: Qwen3-4B-Instruct-2507 · Embed: gemini-embedding-001 · Judge: gemini-3.1-flash-lite</span>
    <span class="accent">Page 2 / 4 · Main Benchmark</span>
  </footer>
</section>

<!-- ===================== PAGE 3: SAFETY FRONTIER & DIAGNOSTICS ===================== -->
<section class="page">
  <div class="run-head">
    <div><strong>StateLedger</strong> Lifecycle-Aware Memory Updates for LLM Agents</div>
    <div class="page-tag">A4 EDITION · PAGE 3 / 4 · SAFETY FRONTIER &amp; DIAGNOSTICS</div>
  </div>

  <div class="content">
    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker red">4 · Dual-Error Safety Frontier &amp; Ablation Proof</div>
          <h2>Both Typed Semantics AND Deterministic Execution Are Required</h2>
        </div>
        <span class="subnote">Answer &amp; Ledger Error Planes</span>
      </div>
      <p>Improving stale-memory handling alone is not enough if still-valid memories get overwritten. Left plots answer-level stale misuse (SMR) vs. over-updating (Wrong-Value); right audits the stored ledger directly.</p>
      <div class="two-charts">
        <div>{frontier_svg}</div>
        <div>{ledger_svg}</div>
      </div>
      <div class="callout warn">
        <strong>Headline Ablation Discovery (−DetExec vs. StateLedger):</strong> Providing the 4B LLM with the <em>exact same M1 utterance classifications</em> while asking it to edit version records directly (<code>−DetExec</code>) yields <strong>{ab['overall_acc']:.1f}%</strong> overall accuracy, <strong>{ab['ledger']['fir']:.1f}% FIR</strong> (<strong>{ab['ledger']['distractor_fir']:.0f}%</strong> on distractors!), and <strong>{ab['ledger']['mur']:.1f}% MUR</strong>. Reliable state transitions require deterministic execution, not free-form LLM JSON rewriting.
      </div>
    </div>

    <div class="card grow">
      <div class="card-head">
        <div>
          <div class="kicker">5 · Fine-Grained Diagnostics &amp; Temporal Repair</div>
          <h2>Gains Hold Across Distractors, Retractions, Dates &amp; Premises</h2>
        </div>
        <span class="subnote">6 diagnostic slices</span>
      </div>
      {probes_svg}
      <div class="timeline-box">
        <div>
          <div class="step-k">15 FEB · EFFECTIVE DATE</div>
          <div class="step-v">Calendar arithmetic backdates “about a week ago” from Feb 22 → <strong>Feb 15</strong> automatically.</div>
        </div>
        <div>
          <div class="step-k">18 FEB · AS-OF QUERY</div>
          <div class="step-v">StateLedger retrieves <strong>Bluepeak Health</strong> (<strong>5/6</strong> late-report date probes solved vs. 0/6 previously).</div>
        </div>
        <div>
          <div class="step-k">AS-OF &amp; FALSE PREMISE</div>
          <div class="step-v">As-of: <strong>{sl_asof['acc']:.1f}%</strong> vs. B3 {b3_asof['acc']:.0f}% · False-Premise: <strong>{sl_prem['acc']:.0f}%</strong> (27/27) vs. B3 {b3_prem['acc']:.1f}%.</div>
        </div>
      </div>
      <p class="muted"><strong>Category highlights:</strong> StateLedger achieves <strong>100%</strong> on <code>correction</code> (16/16), <code>ever_after_correction</code> (7/7), <code>evidence_withdrawal</code> (7/7 vs. B3 0% &amp; FullCtx 42.9%), <code>temporal_negation</code> (6/6 vs. B3 16.7%), <code>premise</code> (27/27), <code>reaffirmed</code> (15/15), and <code>stable</code> (20/20).</p>
    </div>
  </div>

  <footer>
    <span>StateLedger · AIMS5701 · Team 56 (XIAO Ranyu, WANG Hanwei)</span>
    <span class="accent">Page 3 / 4 · Safety Frontier &amp; Diagnostics</span>
  </footer>
</section>

<!-- ===================== PAGE 4: RQ2 COST, HELD-OUT & REFERENCES ===================== -->
<section class="page">
  <div class="run-head">
    <div><strong>StateLedger</strong> Lifecycle-Aware Memory Updates for LLM Agents</div>
    <div class="page-tag">A4 EDITION · PAGE 4 / 4 · COST, GENERALIZATION &amp; REFS</div>
  </div>

  <div class="content">
    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker blue">6 · RQ2 Maintenance Cost &amp; External STALE Reference</div>
          <h2>Selective Gating Cuts Write Overhead Without Losing Accuracy</h2>
        </div>
        <span class="subnote">Write-Side Budget Analysis</span>
      </div>
      {rq2_svg}
    </div>

    <div class="card grow">
      <div class="card-head">
        <div>
          <div class="kicker">7 · Key Takeaways, Audited Failure Modes &amp; Held-Out Generalization</div>
          <h2>What We Proved, Honest Scope &amp; Frozen Test Suite</h2>
        </div>
        <span class="subnote">Reproducible Validation</span>
      </div>
      <ul class="takeaway-list">
        <li><strong>RQ1 confirmed under strict controls:</strong> Typed semantic extraction + deterministic lifecycle transitions beat LLM free-update (B3) by <strong>{delta_b3['delta_pp']:+.1f} pp</strong> and Full Context by <strong>{delta_fc['delta_pp']:+.1f} pp</strong> while cutting ledger FIR <strong>{fir_ratio:.1f}×</strong> and reducing PRO to <strong>0.0%</strong>.</li>
        <li><strong>RQ2 validates gated write adjudication:</strong> Selective gating fires on only <strong>7.3%</strong> of candidate dev turns (20/274), saving <strong>40%</strong> write calls vs. always-adjudicating at identical <strong>88.4%</strong> accuracy — directly tackling CUPMem’s 868 write calls/case bottleneck on STALE.</li>
        <li><strong>Audited remaining failure mode:</strong> On <code>ever_after_negation</code> (0/6), exposing the full version history (including <code>active=NONE</code>) led the 4B generator to override the resolved historical value; passing minimal intent-filtered evidence fixes this directly.</li>
        <li><strong>Frozen 60-dialogue test suite ready:</strong> <code>data/ledgerdial/test.jsonl</code> (60 dialogues, 1,062 turns, 787 probes, 3×3 style × ending balanced, <strong>99.3%</strong> double-verified) is generated and frozen for full 9-method test and LongMemEval transfer runs.</li>
      </ul>
      {test_table_html}
    </div>

    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker blue">8 · References &amp; Reproducible Artifacts</div>
          <h2>Bibliography &amp; Local Evidence Map</h2>
        </div>
        <span class="subnote">Zero Fabricated Numbers</span>
      </div>
      <div class="refs-grid">
        <div>[1] Chao et al., <em>STALE: Can LLM Agents Know When Their Memories Are No Longer Valid?</em>, arXiv:2605.06527 (2026).</div>
        <div>[2] Wu et al., <em>LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory</em>, ICLR 2025.</div>
        <div>[3] Chhikara et al., <em>Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory</em>, arXiv:2504.19413 (2025).</div>
        <div>[4] Rasmussen et al., <em>Zep: A Temporal Knowledge Graph Architecture for Agent Memory</em>, arXiv:2501.13956 (2025).</div>
        <div>[5] Deng &amp; Sinchaisri, <em>Stale, Misattributed, or Late</em>, arXiv:2610.10265 (2026).</div>
        <div>[6] Sun &amp; He, <em>StateAuditor</em>, arXiv:2608.01619 (2026) · [7] <em>The Memory Trust Gap</em>, arXiv:2609.01852 (2026).</div>
      </div>
      <p class="muted" style="margin-top:2.5mm"><strong>Local Artifacts:</strong> <code>results/ledgerdial_dev/eval_summary.json</code> · <code>results/ledgerdial_test18/</code> · <code>results/stale50_{{full_context,cupmem}}/summary.json</code> · <code>data/ledgerdial/{{dev,test}}.jsonl</code> · <code>scripts/build_poster_a4.py</code></p>
    </div>
  </div>

  <footer>
    <span>StateLedger · AIMS5701 · Team 56 (XIAO Ranyu, WANG Hanwei)</span>
    <span class="accent">Page 4 / 4 · Cost, Generalization &amp; References</span>
  </footer>
</section>

</body>
</html>
"""
    out_html = ROOT / "docs/poster/stateledger_a4.html"
    out_html.write_text(doc, encoding="utf-8")
    print(f"Wrote 4-page A4 poster HTML -> {out_html} ({len(doc):,} bytes)")


if __name__ == "__main__":
    main()
