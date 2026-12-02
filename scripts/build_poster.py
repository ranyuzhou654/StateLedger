"""Generate the final publication-grade A1 landscape academic poster from frozen 60-dialogue test results.

Reads:
  - results/ledgerdial_test/eval_summary.json (PRIMARY: 60 frozen held-out test dialogues, 787 probes)
  - results/ledgerdial_test/error_attribution_stateledger.json
  - results/ledgerdial_dev/eval_summary.json (dev freeze reference)
  - results/longmemeval_ku/summary.json (78 real-world knowledge-update items)
  - results/stale50_{full_context,cupmem}/summary.json (49 shared STALE items)

Writes:
  - docs/poster/stateledger.html
"""
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _esc(s) -> str:
    return html.escape(str(s))


def build_architecture_svg() -> str:
    """Clean horizontal/two-tier SVG pipeline + 4-state lifecycle state machine."""
    return """<svg viewBox="0 0 920 370" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block">
  <defs>
    <marker id="arr" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="#3B5978"/>
    </marker>
    <marker id="arr-teal" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="#0B7A6B"/>
    </marker>
    <marker id="arr-amber" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="#C2591A"/>
    </marker>
    <marker id="arr-red" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="#B83B28"/>
    </marker>
  </defs>

  <rect x="4" y="6" width="912" height="198" rx="10" fill="#F4F8F7" stroke="#D2E2DE" stroke-width="1.2"/>
  <text x="18" y="25" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" letter-spacing="1.4" fill="#0B7A6B">WRITE PATH  ·  LIFECYCLE-AWARE INGESTION</text>

  <rect x="4" y="216" width="522" height="148" rx="10" fill="#FAF8F3" stroke="#E2DDD0" stroke-width="1.2"/>
  <text x="18" y="236" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" letter-spacing="1.4" fill="#3B5978">READ PATH  ·  MINIMAL M3 EVIDENCE &amp; PREMISE CHECK</text>

  <rect x="538" y="216" width="378" height="148" rx="10" fill="#F7F8FA" stroke="#D5DCE3" stroke-width="1.2"/>
  <text x="552" y="236" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" letter-spacing="1.4" fill="#102A3A">FACT VERSION STATE MACHINE</text>

  <!-- WRITE PATH NODES -->
  <rect x="18" y="42" width="126" height="76" rx="8" fill="#FFFFFF" stroke="#8FA3AE" stroke-width="1.5"/>
  <text x="81" y="67" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#102A3A">User Turn</text>
  <text x="81" y="86" text-anchor="middle" font-family="Menlo, monospace" font-size="11" fill="#4A606D">(t, date, text)</text>
  <text x="81" y="104" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#637885">Streaming input</text>

  <line x1="144" y1="80" x2="172" y2="80" stroke="#3B5978" stroke-width="2" marker-end="url(#arr)"/>

  <rect x="175" y="38" width="182" height="84" rx="8" fill="#FFFFFF" stroke="#0B7A6B" stroke-width="2"/>
  <rect x="175" y="38" width="182" height="22" rx="8" fill="#0B7A6B"/>
  <rect x="175" y="50" width="182" height="10" fill="#0B7A6B"/>
  <text x="266" y="53" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11" font-weight="700" letter-spacing="0.8" fill="#FFFFFF">M1 · SEMANTIC EXTRACTOR</text>
  <text x="266" y="79" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="12.2" font-weight="700" fill="#102A3A">10 Utterance Types</text>
  <text x="266" y="96" text-anchor="middle" font-family="Menlo, monospace" font-size="10.2" fill="#3D5662">entity · slot · value · pol</text>
  <text x="266" y="112" text-anchor="middle" font-family="Menlo, monospace" font-size="10.2" fill="#3D5662">time_expr · confidence</text>

  <line x1="357" y1="80" x2="388" y2="80" stroke="#0B7A6B" stroke-width="2" marker-end="url(#arr-teal)"/>

  <polygon points="444,36 498,80 444,124 390,80" fill="#FFF7ED" stroke="#C2591A" stroke-width="2"/>
  <text x="444" y="73" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#9A3412">M4 Gate</text>
  <text x="444" y="89" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#9A3412">Ambiguous or</text>
  <text x="444" y="102" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#9A3412">Conflict?</text>

  <line x1="498" y1="80" x2="554" y2="80" stroke="#0B7A6B" stroke-width="2.2" marker-end="url(#arr-teal)"/>
  <text x="526" y="71" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#0B7A6B">Clear (90%)</text>

  <line x1="444" y1="124" x2="444" y2="145" stroke="#C2591A" stroke-width="2" marker-end="url(#arr-amber)"/>
  <text x="492" y="139" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#C2591A">Unclear (10%)</text>

  <rect x="348" y="147" width="192" height="46" rx="7" fill="#FFF2E6" stroke="#C2591A" stroke-width="1.6"/>
  <text x="444" y="166" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="12" font-weight="700" fill="#9A3412">LLM Adjudicator (RQ2)</text>
  <text x="444" y="183" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#7C2D12">Compares turn vs. active slot history</text>

  <path d="M 540 170 L 642 170 L 642 125" fill="none" stroke="#C2591A" stroke-width="2" marker-end="url(#arr-amber)"/>

  <rect x="556" y="38" width="172" height="84" rx="8" fill="#0B7A6B" stroke="#085A4F" stroke-width="1.5"/>
  <text x="642" y="61" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11" font-weight="700" letter-spacing="0.8" fill="#A7F3D0">DETERMINISTIC CODE</text>
  <text x="642" y="81" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#FFFFFF">Lifecycle Executor</text>
  <text x="642" y="99" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" fill="#D1FAE5">Exact state transitions</text>
  <text x="642" y="114" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" fill="#D1FAE5">+ Relative-date math</text>

  <line x1="728" y1="80" x2="755" y2="80" stroke="#0B7A6B" stroke-width="2" marker-end="url(#arr-teal)"/>

  <rect x="758" y="38" width="144" height="152" rx="8" fill="#102A3A" stroke="#0B1F2A" stroke-width="1.5"/>
  <text x="830" y="61" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#FFFFFF">FactLedger</text>
  <line x1="772" y1="71" x2="888" y2="71" stroke="#365567" stroke-width="1"/>
  <text x="772" y="90" font-family="Menlo, monospace" font-size="10.3" fill="#99F6E4">• valid_from / to</text>
  <text x="772" y="108" font-family="Menlo, monospace" font-size="10.3" fill="#99F6E4">• recorded_date</text>
  <text x="772" y="126" font-family="Menlo, monospace" font-size="10.3" fill="#99F6E4">• status (4-way)</text>
  <text x="772" y="144" font-family="Menlo, monospace" font-size="10.3" fill="#99F6E4">• source_turn</text>
  <rect x="770" y="156" width="120" height="24" rx="5" fill="#1B3E52"/>
  <text x="830" y="172" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" font-weight="600" fill="#E0F2FE">+ Full Audit Log</text>

  <!-- READ PATH -->
  <rect x="18" y="256" width="110" height="84" rx="8" fill="#FFFFFF" stroke="#8FA3AE" stroke-width="1.5"/>
  <text x="73" y="281" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13" font-weight="700" fill="#102A3A">Query</text>
  <text x="73" y="299" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#4A606D">current · past</text>
  <text x="73" y="314" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#4A606D">ever · as_of</text>
  <text x="73" y="329" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#4A606D">false-premise</text>

  <line x1="128" y1="298" x2="152" y2="298" stroke="#3B5978" stroke-width="2" marker-end="url(#arr)"/>

  <rect x="155" y="254" width="212" height="88" rx="8" fill="#FFFFFF" stroke="#3B5978" stroke-width="2"/>
  <rect x="155" y="254" width="212" height="21" rx="8" fill="#3B5978"/>
  <rect x="155" y="266" width="212" height="9" fill="#3B5978"/>
  <text x="261" y="269" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" font-weight="700" letter-spacing="0.7" fill="#FFFFFF">M3 · DETERMINISTIC READER</text>
  <text x="261" y="292" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.6" font-weight="700" fill="#102A3A">Intent-Filtered Minimal Evidence</text>
  <text x="261" y="310" text-anchor="middle" font-family="Menlo, monospace" font-size="9.8" fill="#0B7A6B">SUPPORTED · OUTDATED · UNRESOLVED</text>
  <text x="261" y="329" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.4" fill="#526875">Single target record (MemTrapBench)</text>

  <line x1="367" y1="298" x2="391" y2="298" stroke="#3B5978" stroke-width="2" marker-end="url(#arr)"/>

  <rect x="394" y="256" width="120" height="84" rx="8" fill="#E6F5F1" stroke="#0B7A6B" stroke-width="1.8"/>
  <text x="454" y="284" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13" font-weight="700" fill="#085A4F">Grounded</text>
  <text x="454" y="302" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13" font-weight="700" fill="#085A4F">Answer</text>
  <text x="454" y="323" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.3" fill="#0B7A6B">99.7% gen fidelity</text>

  <path d="M 830 190 L 830 209 L 352 209 L 352 251" fill="none" stroke="#3B5978" stroke-width="1.6" stroke-dasharray="5,4" marker-end="url(#arr)"/>

  <!-- STATE MACHINE -->
  <path d="M 580 264 C 574 244, 626 244, 620 264" fill="none" stroke="#0B7A6B" stroke-width="1.6" marker-end="url(#arr-teal)"/>
  <text x="600" y="246" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="9.8" font-weight="700" fill="#0B7A6B">reaffirm (confirm)</text>

  <rect x="554" y="264" width="92" height="34" rx="17" fill="#0B7A6B"/>
  <text x="600" y="285" text-anchor="middle" font-family="Menlo, monospace" font-size="11.8" font-weight="700" fill="#FFFFFF">active</text>

  <rect x="762" y="250" width="140" height="32" rx="16" fill="#E2E8F0" stroke="#475569" stroke-width="1.5"/>
  <text x="832" y="270" text-anchor="middle" font-family="Menlo, monospace" font-size="11.5" font-weight="700" fill="#1E293B">superseded</text>

  <rect x="762" y="302" width="140" height="32" rx="16" fill="#FEE2E2" stroke="#B83B28" stroke-width="1.5"/>
  <text x="832" y="322" text-anchor="middle" font-family="Menlo, monospace" font-size="11.5" font-weight="700" fill="#991B1B">retracted</text>

  <rect x="554" y="314" width="132" height="28" rx="14" fill="#FEF3C7" stroke="#B45309" stroke-width="1.4"/>
  <text x="620" y="332" text-anchor="middle" font-family="Menlo, monospace" font-size="10.5" font-weight="700" fill="#92400E">needs_review</text>

  <line x1="646" y1="275" x2="759" y2="266" stroke="#475569" stroke-width="1.8" marker-end="url(#arr)"/>
  <text x="703" y="261" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="9.8" font-weight="700" fill="#334155">temporal / late</text>

  <path d="M 646 287 Q 704 294 759 316" fill="none" stroke="#B83B28" stroke-width="1.8" marker-end="url(#arr-red)"/>
  <rect x="676" y="286" width="82" height="15" rx="3" fill="#F7F8FA" opacity="0.92"/>
  <text x="717" y="297" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="9.5" font-weight="700" fill="#991B1B">correct / withdraw</text>

  <text x="727" y="356" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="9.8" fill="#475569">historical → past only · hypothetical → no-op · third-party → separate entity</text>
</svg>"""


def build_main_bars_svg(methods_data: dict) -> str:
    """Horizontal accuracy bars with 95% clustered-bootstrap CI whiskers for all 9 frozen methods on 60 test dialogues."""
    order = [
        ("stateledger", "StateLedger (Selective · M1+M3+M4)", "#0B7A6B", True),
        ("stateledger_never", "StateLedger (Never Adjudicate)", "#3F8E84", False),
        ("stateledger_always", "StateLedger (Always Adjudicate)", "#155E63", False),
        ("full_context", "B4 · Full Context (Reference Ceiling)", "#3B5978", False),
        ("rag", "B2 · Vector RAG (BGE-M3, top-4)", "#6B8296", False),
        ("ablation_no_det", "Ablation · −DetExec (LLM State Edit)", "#D97706", False),
        ("llm_free", "B3 · LLM Free-Update (−Semantics)", "#C84B31", False),
        ("summary", "B1 · Rolling Summary", "#80919C", False),
        ("window", "B0 · Sliding Window (last 4 turns)", "#9AA8B2", False),
    ]
    row_h = 33
    top_pad = 16
    left_x = 305
    bar_w = 490
    svg_h = top_pad + len(order) * row_h + 26

    parts = [f'<svg viewBox="0 0 905 {svg_h}" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block">']
    for pct_tick in (0, 20, 40, 60, 80, 100):
        x = left_x + bar_w * pct_tick / 100.0
        parts.append(f'<line x1="{x:.1f}" y1="{top_pad - 4}" x2="{x:.1f}" y2="{top_pad + len(order)*row_h}" stroke="#E3E8E6" stroke-width="1" stroke-dasharray="3,3"/>')
        parts.append(f'<text x="{x:.1f}" y="{top_pad + len(order)*row_h + 15}" text-anchor="middle" font-family="Menlo, monospace" font-size="11.5" fill="#5A6E78">{pct_tick}%</text>')

    for idx, (key, label, color, is_hero) in enumerate(order):
        m = methods_data[key]
        acc = m["overall_acc"]
        lo, hi = m["overall_ci95"]
        y = top_pad + idx * row_h
        if is_hero:
            parts.append(f'<rect x="0" y="{y - 3}" width="902" height="{row_h - 1}" rx="6" fill="#E6F5F1"/>')

        fw = "700" if is_hero else "500"
        lcol = "#085A4F" if is_hero else "#1A2E38"
        parts.append(f'<text x="{left_x - 12}" y="{y + 18.5}" text-anchor="end" font-family="Helvetica Neue, Arial, sans-serif" font-size="13.5" font-weight="{fw}" fill="{lcol}">{_esc(label)}</text>')

        w = max(2.0, bar_w * acc / 100.0)
        parts.append(f'<rect x="{left_x}" y="{y + 5}" width="{w:.1f}" height="18.5" rx="4" fill="{color}"/>')

        x_lo = left_x + bar_w * lo / 100.0
        x_hi = left_x + bar_w * hi / 100.0
        cy = y + 14.2
        parts.append(f'<line x1="{x_lo:.1f}" y1="{cy:.1f}" x2="{x_hi:.1f}" y2="{cy:.1f}" stroke="#0B1F2A" stroke-width="2"/>')
        parts.append(f'<line x1="{x_lo:.1f}" y1="{cy - 4.5:.1f}" x2="{x_lo:.1f}" y2="{cy + 4.5:.1f}" stroke="#0B1F2A" stroke-width="1.8"/>')
        parts.append(f'<line x1="{x_hi:.1f}" y1="{cy - 4.5:.1f}" x2="{x_hi:.1f}" y2="{cy + 4.5:.1f}" stroke="#0B1F2A" stroke-width="1.8"/>')

        vx = max(x_hi + 8, left_x + w + 8)
        parts.append(f'<text x="{vx:.1f}" y="{y + 18.5}" font-family="Menlo, monospace" font-size="13" font-weight="700" fill="{lcol}">{acc:.1f}%</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def build_safety_frontier_svg(methods_data: dict) -> str:
    """2D Trade-Off Scatter Plot on 60 held-out test dialogues: SMR ↓ vs. Wrong-Value ↓."""
    W, H = 440, 275
    pl, pr, pt, pb = 54, 18, 22, 46
    pw, ph = W - pl - pr, H - pt - pb
    x_max, y_max = 22.0, 56.0

    def sx(v):
        return pl + pw * (v / x_max)

    def sy(v):
        return pt + ph * (1.0 - v / y_max)

    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block">']
    parts.append(f'<rect x="{pl}" y="{sy(10):.1f}" width="{sx(5) - pl:.1f}" height="{pt + ph - sy(10):.1f}" fill="#E6F5F1"/>')
    parts.append(f'<rect x="{pl + 6}" y="{pt + 4}" width="184" height="19" rx="4" fill="#E6F5F1" stroke="#99DFD3" stroke-width="0.9"/>')
    parts.append(f'<text x="{pl + 13}" y="{pt + 17}" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.2" font-weight="700" fill="#085A4F">↙ Origin = Zero Stale &amp; Over-Update</text>')

    for step in (0, 5, 10, 15, 20):
        x = sx(step)
        parts.append(f'<line x1="{x:.1f}" y1="{pt}" x2="{x:.1f}" y2="{pt + ph}" stroke="#E5EAE8" stroke-width="1"/>')
        parts.append(f'<text x="{x:.1f}" y="{pt + ph + 16}" text-anchor="middle" font-family="Menlo, monospace" font-size="10.5" fill="#5A6E78">{step}%</text>')
    for step in (0, 10, 20, 30, 40, 50):
        y = sy(step)
        parts.append(f'<line x1="{pl}" y1="{y:.1f}" x2="{pl + pw}" y2="{y:.1f}" stroke="#E5EAE8" stroke-width="1"/>')
        parts.append(f'<text x="{pl - 8}" y="{y + 4:.1f}" text-anchor="end" font-family="Menlo, monospace" font-size="10.5" fill="#5A6E78">{step}%</text>')

    parts.append(f'<line x1="{pl}" y1="{pt + ph}" x2="{pl + pw}" y2="{pt + ph}" stroke="#102A3A" stroke-width="1.5"/>')
    parts.append(f'<line x1="{pl}" y1="{pt}" x2="{pl}" y2="{pt + ph}" stroke="#102A3A" stroke-width="1.5"/>')
    parts.append(f'<text x="{pl + pw/2:.1f}" y="{H - 8}" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#102A3A">Under-Updating · Stale Misuse Rate (SMR ↓)</text>')
    parts.append(f'<text x="15" y="{pt + ph/2:.1f}" text-anchor="middle" transform="rotate(-90 15 {pt + ph/2:.1f})" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#102A3A">Over-Updating · Wrong-Value ↓</text>')

    # Actual 60-dialogue test coords (SMR, Wrong):
    # stateledger: (1.0, 0.0) | llm_free: (17.5, 49.0) | ablation_no_det: (12.3, 33.2)
    # full_context: (13.0, 16.6) | rag: (17.0, 13.4) | summary: (18.8, 15.8) | window: (9.3, 5.1)
    pts = [
        ("stateledger", "StateLedger (1.0%, 0.0%)", "#0B7A6B", 8.5, 4, -22, "start"),
        ("llm_free", "B3 Free-Update (17.5%, 49.0%)", "#C84B31", 7.2, -10, 4, "end"),
        ("ablation_no_det", "−DetExec (12.3%, 33.2%)", "#D97706", 7.0, 10, 4, "start"),
        ("full_context", "B4 FullCtx", "#3B5978", 6.5, -10, -7, "end"),
        ("rag", "B2 RAG", "#6B8296", 6.0, -9, 13, "end"),
        ("summary", "B1 Summary", "#6E808C", 5.8, -10, -10, "end"),
        ("window", "B0 Window (low recall)", "#8E9EA8", 5.8, 10, 4, "start"),
    ]
    for key, lbl, col, rad, dx, dy, anchor in pts:
        m = methods_data[key]
        x, y = sx(m["smr"]), sy(m["wrong_value_rate"])
        stroke = "#FFFFFF" if key != "stateledger" else "#064E3B"
        sw = 1.6 if key != "stateledger" else 2.4
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rad}" fill="{col}" stroke="{stroke}" stroke-width="{sw}"/>')
        fw = "700" if key in ("stateledger", "llm_free", "ablation_no_det") else "600"
        parts.append(f'<text x="{x + dx:.1f}" y="{y + dy:.1f}" text-anchor="{anchor}" font-family="Helvetica Neue, Arial, sans-serif" font-size="11" font-weight="{fw}" fill="{col}">{_esc(lbl)}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def build_ledger_bars_svg(methods_data: dict) -> str:
    """Grouped bar chart of Ledger-level FIR↓, Distractor FIR↓, and MUR↓ on 60 held-out test dialogues."""
    items = [
        ("llm_free", "B3 Free-Update\n(−Semantics)"),
        ("ablation_no_det", "Ablation\n(−DetExec)"),
        ("stateledger_never", "StateLedger\n(Never Adj)"),
        ("stateledger", "StateLedger\n(Selective)"),
        ("stateledger_always", "StateLedger\n(Always Adj)"),
    ]
    W, H = 445, 275
    pl, pr, pt, pb = 46, 12, 34, 48
    pw, ph = W - pl - pr, H - pt - pb
    y_max = 100.0

    def sy(v):
        return pt + ph * (1.0 - v / y_max)

    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block">']
    leg = [("FIR (all) ↓", "#C84B31", 50), ("Distractor FIR ↓", "#E07A5F", 148), ("MUR (missed upd) ↓", "#3B5978", 272)]
    for lbl, col, lx in leg:
        parts.append(f'<rect x="{lx}" y="6" width="11" height="11" rx="2.5" fill="{col}"/>')
        parts.append(f'<text x="{lx + 15}" y="15.5" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" font-weight="700" fill="#1A2E38">{lbl}</text>')

    for tick in (0, 20, 40, 60, 80, 100):
        y = sy(tick)
        parts.append(f'<line x1="{pl}" y1="{y:.1f}" x2="{pl + pw}" y2="{y:.1f}" stroke="#E5EAE8" stroke-width="1"/>')
        parts.append(f'<text x="{pl - 7}" y="{y + 4:.1f}" text-anchor="end" font-family="Menlo, monospace" font-size="10.2" fill="#5A6E78">{tick}%</text>')

    parts.append(f'<line x1="{pl}" y1="{pt + ph}" x2="{pl + pw}" y2="{pt + ph}" stroke="#102A3A" stroke-width="1.5"/>')

    gw = pw / len(items)
    bw = 17.5
    for i, (key, lbl) in enumerate(items):
        led = methods_data[key]["ledger"]
        cx = pl + (i + 0.5) * gw
        if key == "stateledger":
            parts.append(f'<rect x="{pl + i*gw + 3:.1f}" y="{pt - 4}" width="{gw - 6:.1f}" height="{ph + 4}" rx="5" fill="#E6F5F1"/>')
        vals = [(led["fir"], "#C84B31", -bw - 2.5), (led["distractor_fir"], "#E07A5F", 0), (led["mur"], "#3B5978", bw + 2.5)]
        for v, col, off in vals:
            bh = max(2.5, ph * v / y_max)
            bx = cx + off - bw / 2
            by = pt + ph - bh
            parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw}" height="{bh:.1f}" rx="2.5" fill="{col}"/>')
            parts.append(f'<text x="{bx + bw/2:.1f}" y="{by - 3.5:.1f}" text-anchor="middle" font-family="Menlo, monospace" font-size="9.5" font-weight="700" fill="{col}">{v:.0f}</text>')
        l1, l2 = lbl.split("\n")
        fw = "700" if key == "stateledger" else "600"
        tc = "#085A4F" if key == "stateledger" else "#1A2E38"
        parts.append(f'<text x="{cx:.1f}" y="{pt + ph + 16}" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.6" font-weight="{fw}" fill="{tc}">{_esc(l1)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{pt + ph + 30}" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="9.8" fill="#5A6E78">{_esc(l2)}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def build_style_and_probes_svg(methods_data: dict) -> str:
    """Grouped bar chart: 3 Phrasing Styles (Direct / Conv / UNSEEN Indirect) + 3 Hard Probe Slices on 60 test dialogues."""
    def b_acc(m_key: str, types: list[str]) -> float:
        bt = methods_data[m_key]["by_type"]
        ok = sum(bt[t]["ok"] for t in types if t in bt)
        n = sum(bt[t]["n"] for t in types if t in bt)
        return 100.0 * ok / n if n else 0.0

    groups = [
        ("Direct Style\n(20 test)", lambda m: methods_data[m]["by_style"]["direct"]["acc"], False),
        ("Conversational\n(20 test)", lambda m: methods_data[m]["by_style"]["conversational"]["acc"], False),
        ("UNSEEN Indirect\n(20 test)", lambda m: methods_data[m]["by_style"]["indirect"]["acc"], True),
        ("3-Way Existence\n(Neg/Corr/Wdr)", lambda m: b_acc(m, ["temporal_negation", "ever_after_negation", "correction", "ever_after_correction", "evidence_withdrawal"]), False),
        ("As-Of Date\n(86 probes)", lambda m: b_acc(m, ["as_of"]), False),
        ("False Premise\n(79 probes)", lambda m: b_acc(m, ["premise"]), False),
    ]
    series = [
        ("stateledger", "StateLedger", "#0B7A6B"),
        ("full_context", "B4 Full Context", "#3B5978"),
        ("rag", "B2 Vector RAG", "#7D93A6"),
        ("llm_free", "B3 Free-Update", "#C84B31"),
    ]
    W, H = 740, 248
    pl, pr, pt, pb = 46, 12, 30, 44
    pw, ph = W - pl - pr, H - pt - pb

    def sy(v):
        return pt + ph * (1.0 - v / 100.0)

    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block">']
    for idx, (_, name, col) in enumerate(series):
        lx = 52 + idx * 168
        parts.append(f'<rect x="{lx}" y="4" width="12" height="12" rx="3" fill="{col}"/>')
        parts.append(f'<text x="{lx + 17}" y="14" font-family="Helvetica Neue, Arial, sans-serif" font-size="12" font-weight="700" fill="#1A2E38">{name}</text>')

    for tick in (0, 25, 50, 75, 100):
        y = sy(tick)
        parts.append(f'<line x1="{pl}" y1="{y:.1f}" x2="{pl + pw}" y2="{y:.1f}" stroke="#E5EAE8" stroke-width="1"/>')
        parts.append(f'<text x="{pl - 8}" y="{y + 4:.1f}" text-anchor="end" font-family="Menlo, monospace" font-size="11" fill="#5A6E78">{tick}%</text>')

    gw = pw / len(groups)
    # Highlight unseen indirect group + vertical divider between Style and Probe sections
    parts.append(f'<rect x="{pl + 2*gw + 4:.1f}" y="{pt - 4}" width="{gw - 8:.1f}" height="{ph + 4}" rx="5" fill="#FFF7ED"/>')
    parts.append(f'<line x1="{pl + 3*gw:.1f}" y1="{pt - 4}" x2="{pl + 3*gw:.1f}" y2="{pt + ph + 36}" stroke="#B8C7C2" stroke-width="1.2" stroke-dasharray="4,3"/>')
    parts.append(f'<line x1="{pl}" y1="{pt + ph}" x2="{pl + pw}" y2="{pt + ph}" stroke="#102A3A" stroke-width="1.5"/>')

    bw = 20
    for bi, (label, fn, is_unseen) in enumerate(groups):
        cx = pl + (bi + 0.5) * gw
        for si, (mk, _, col) in enumerate(series):
            val = fn(mk)
            off = (si - 1.5) * (bw + 2)
            bx = cx + off - bw / 2
            bh = max(2.0, ph * val / 100.0)
            by = pt + ph - bh
            parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw}" height="{bh:.1f}" rx="3" fill="{col}"/>')
            if si in (0, 3):
                parts.append(f'<text x="{bx + bw/2:.1f}" y="{by - 3.5:.1f}" text-anchor="middle" font-family="Menlo, monospace" font-size="10.2" font-weight="700" fill="{col}">{val:.0f}</text>')
        l1, l2 = label.split("\n")
        tc = "#9A3412" if is_unseen else "#102A3A"
        parts.append(f'<text x="{cx:.1f}" y="{pt + ph + 16}" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.4" font-weight="700" fill="{tc}">{_esc(l1)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{pt + ph + 31}" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.6" fill="#526875">{_esc(l2)}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def build_rq2_and_external_svg(methods_data: dict, lme: dict) -> str:
    """Dual panel SVG: Left = RQ2 Write Cost on 60 Test Dialogues; Right = External STALE + LongMemEval Checks."""
    never = methods_data["stateledger_never"]
    sel = methods_data["stateledger"]
    alw = methods_data["stateledger_always"]
    trig = sel["usage"]["adjudicator"]["triggers"]
    cand = sel["usage"]["adjudicator"]["candidate_turns"]
    trig_pct = 100.0 * trig / max(cand, 1)

    W, H = 740, 212
    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block">']

    # LEFT PANEL: RQ2 on 60 Held-Out Test Dialogues
    parts.append('<rect x="2" y="2" width="376" height="208" rx="8" fill="#F8FAF9" stroke="#D8E3DF" stroke-width="1.2"/>')
    parts.append('<text x="15" y="21" font-family="Helvetica Neue, Arial, sans-serif" font-size="11" font-weight="700" letter-spacing="0.7" fill="#0B7A6B">RQ2 · 60-DIALOGUE HELD-OUT WRITE COST</text>')

    rows = [
        ("Never (0 adj · 0%)", never["usage"]["write"]["calls"], never["overall_acc"], "#4A9E91", False),
        (f"Selective ({trig} adj · {trig_pct:.1f}%)", sel["usage"]["write"]["calls"], sel["overall_acc"], "#0B7A6B", True),
        ("Always (785 adj · 100%)", alw["usage"]["write"]["calls"], alw["overall_acc"], "#164E63", False),
    ]
    max_calls = max(r[1] for r in rows)
    for i, (lbl, calls, acc, col, hero) in enumerate(rows):
        y = 40 + i * 48
        if hero:
            parts.append(f'<rect x="9" y="{y - 6}" width="362" height="42" rx="6" fill="#E6F5F1"/>')
        fw = "700" if hero else "600"
        parts.append(f'<text x="16" y="{y + 10}" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.8" font-weight="{fw}" fill="#102A3A">{_esc(lbl)}</text>')
        parts.append(f'<text x="364" y="{y + 10}" text-anchor="end" font-family="Menlo, monospace" font-size="11.6" font-weight="700" fill="{col}">{acc:.1f}% · {calls:,} calls</text>')
        bw = 348 * (calls / max_calls)
        parts.append(f'<rect x="16" y="{y + 18}" width="348" height="10" rx="5" fill="#E2E8E5"/>')
        parts.append(f'<rect x="16" y="{y + 18}" width="{bw:.1f}" height="10" rx="5" fill="{col}"/>')

    parts.append('<text x="15" y="197" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.4" font-weight="700" fill="#085A4F">Selective beats Always (+0.6 pp, p&lt;.05) with −38.4% write calls.</text>')

    # RIGHT PANEL: External Benchmarks (STALE 49 + LongMemEval 78 KU)
    parts.append('<rect x="390" y="2" width="348" height="208" rx="8" fill="#FAF8F3" stroke="#E2DDD0" stroke-width="1.2"/>')
    parts.append('<text x="404" y="21" font-family="Helvetica Neue, Arial, sans-serif" font-size="11" font-weight="700" letter-spacing="0.7" fill="#3B5978">EXTERNAL · STALE [1] &amp; LONGMEMEVAL [2]</text>')

    # STALE (top half)
    parts.append('<text x="404" y="39" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.4" font-weight="700" fill="#475569">STALE (49 shared · DeepSeek V4.1F · cost reference)</text>')
    ext_rows = [
        ("Full Context (0 write calls)", 24.3, "#8A99A4", 46),
        ("CUPMem [1] (868 calls/case · 9× tok)", 80.9, "#3B5978", 74),
    ]
    for lbl, acc, col, y in ext_rows:
        parts.append(f'<text x="404" y="{y + 8}" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" font-weight="600" fill="#102A3A">{lbl}</text>')
        parts.append(f'<text x="726" y="{y + 8}" text-anchor="end" font-family="Menlo, monospace" font-size="11" font-weight="700" fill="{col}">{acc:.1f}%</text>')
        parts.append(f'<rect x="404" y="{y + 13}" width="322" height="8" rx="4" fill="#E6E4DC"/>')
        parts.append(f'<rect x="404" y="{y + 13}" width="{322 * acc / 100.0:.1f}" height="8" rx="4" fill="{col}"/>')

    parts.append('<line x1="404" y1="106" x2="726" y2="106" stroke="#DDD6C7" stroke-width="1"/>')

    # LongMemEval (bottom half)
    lm = lme["methods"]
    parts.append('<text x="404" y="122" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.4" font-weight="700" fill="#9A3412">LongMemEval KU (78 open-schema · Qwen3-4B · boundary check)</text>')
    lme_rows = [
        ("B2 Vector RAG (BGE-M3)", lm["rag"]["acc"], "#6B8296", 129),
        ("B4 Full Context (oracle sessions)", lm["full_context"]["acc"], "#3B5978", 155),
        ("StateLedger-Open (no fixed schema)", lm["stateledger_open"]["acc"], "#C84B31", 181),
    ]
    for lbl, acc, col, y in lme_rows:
        parts.append(f'<text x="404" y="{y + 8}" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" font-weight="600" fill="#102A3A">{lbl}</text>')
        parts.append(f'<text x="726" y="{y + 8}" text-anchor="end" font-family="Menlo, monospace" font-size="11" font-weight="700" fill="{col}">{acc:.1f}%</text>')
        parts.append(f'<rect x="404" y="{y + 13}" width="322" height="8" rx="4" fill="#E6E4DC"/>')
        parts.append(f'<rect x="404" y="{y + 13}" width="{322 * acc / 100.0:.1f}" height="8" rx="4" fill="{col}"/>')

    parts.append("</svg>")
    return "\n".join(parts)


def main():
    test_eval = json.loads((ROOT / "results/ledgerdial_test/eval_summary.json").read_text(encoding="utf-8"))
    err_attr = json.loads((ROOT / "results/ledgerdial_test/error_attribution_stateledger.json").read_text(encoding="utf-8"))
    dev_eval = json.loads((ROOT / "results/ledgerdial_dev/eval_summary.json").read_text(encoding="utf-8"))
    lme = json.loads((ROOT / "results/longmemeval_ku/summary.json").read_text(encoding="utf-8"))

    M = test_eval["methods"]
    P = test_eval["paired_deltas"]

    sl = M["stateledger"]
    b3 = M["llm_free"]
    ab = M["ablation_no_det"]
    fc = M["full_context"]
    rag = M["rag"]
    alw = M["stateledger_always"]

    delta_b3 = P["stateledger_vs_llm_free"]["overall"]
    delta_ab = P["stateledger_vs_ablation_no_det"]["overall"]
    delta_fc = P["stateledger_vs_full_context"]["overall"]
    delta_alw = P["stateledger_vs_stateledger_always"]["overall"]
    write_save_pct = 100.0 * (1.0 - sl["usage"]["write"]["calls"] / alw["usage"]["write"]["calls"])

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
            f"<td>{wc:,}</td>"
            f"</tr>"
        )

    arch_svg = build_architecture_svg()
    bars_svg = build_main_bars_svg(M)
    frontier_svg = build_safety_frontier_svg(M)
    ledger_svg = build_ledger_bars_svg(M)
    probes_svg = build_style_and_probes_svg(M)
    rq2_svg = build_rq2_and_external_svg(M, lme)

    st = err_attr["stages"]
    gen_err = st.get("generation_or_judge", 0)
    tmp_err = st.get("temporal_interval_error", 0)
    ext_err = st.get("extraction_or_transition_error", 0)
    ind_ext = err_attr["by_style"].get("indirect", {}).get("extraction_or_transition_error", 0)
    dev_sl = dev_eval["methods"]["stateledger"]["overall_acc"]

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>StateLedger: Lifecycle-Aware Memory Updates for LLM Agents</title>
<style>
@page {{ size: 841mm 594mm; margin: 0; }}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0; padding: 0;
  background: #ECEAE2;
  color: #102A3A;
  font-family: "Helvetica Neue", -apple-system, BlinkMacSystemFont, Arial, sans-serif;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}}
main {{
  width: 841mm;
  height: 594mm;
  display: flex;
  flex-direction: column;
  background: #F6F4EC;
  overflow: hidden;
}}

/* HERO HEADER */
header {{
  height: 80mm;
  background: radial-gradient(circle at 85% 20%, #164153 0%, #0C2330 62%, #081822 100%);
  color: #FFFFFF;
  padding: 10mm 18mm 9mm;
  display: grid;
  grid-template-columns: 1.78fr 1.07fr;
  gap: 14mm;
  align-items: center;
  border-bottom: 1.4mm solid #0B7A6B;
}}
.eyebrow {{
  display: inline-flex;
  align-items: center;
  gap: 5.5mm;
  font-size: 13pt;
  font-weight: 700;
  letter-spacing: 1.8pt;
  text-transform: uppercase;
  color: #7CE0CE;
  margin-bottom: 4mm;
}}
.eyebrow span.pill {{
  background: rgba(11, 122, 107, 0.34);
  border: 0.35mm solid #2BB39E;
  padding: 1.1mm 3.4mm;
  border-radius: 2mm;
  color: #CCFBF1;
}}
h1 {{
  margin: 0 0 3.2mm;
  font-family: Georgia, "Iowan Old Style", "Times New Roman", serif;
  font-weight: 700;
  font-size: 54pt;
  letter-spacing: -1pt;
  line-height: 1.04;
  color: #FFFFFF;
}}
.subtitle {{
  margin: 0;
  font-size: 18.6pt;
  line-height: 1.3;
  color: #CBE1E6;
}}
.header-right {{
  display: flex;
  flex-direction: column;
  gap: 4.2mm;
}}
.authors {{
  text-align: right;
  font-size: 15.8pt;
  font-weight: 700;
  color: #FFFFFF;
  letter-spacing: 0.5pt;
}}
.authors small {{
  display: block;
  font-size: 11.8pt;
  font-weight: 500;
  color: #9BC0CC;
  margin-top: 1mm;
}}
.kpi-strip {{
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 4mm;
}}
.kpi {{
  background: rgba(255, 255, 255, 0.08);
  border: 0.35mm solid rgba(153, 246, 228, 0.28);
  border-top: 1.1mm solid #2BB39E;
  border-radius: 2.5mm;
  padding: 3.1mm 3.8mm;
}}
.kpi.amber {{ border-top-color: #F59E0B; }}
.kpi .val {{
  font-family: Menlo, "SF Mono", monospace;
  font-size: 25pt;
  font-weight: 700;
  line-height: 1.05;
  color: #FFFFFF;
}}
.kpi .lbl {{
  font-size: 10.2pt;
  font-weight: 600;
  color: #B4D7DF;
  margin-top: 1.2mm;
  line-height: 1.22;
}}

/* 3-COLUMN SWISS GRID */
.body-grid {{
  flex: 1;
  display: grid;
  grid-template-columns: 1.02fr 1.26fr 1.02fr;
  gap: 9.5mm;
  padding: 8.5mm 16mm 7.5mm;
  min-height: 0;
}}
.col {{
  display: flex;
  flex-direction: column;
  gap: 8mm;
  min-height: 0;
}}
.card {{
  background: #FFFFFF;
  border: 0.35mm solid #D7DFDC;
  border-radius: 3.5mm;
  padding: 6mm 7.2mm;
  box-shadow: 0 1.2mm 3.5mm rgba(11, 31, 42, 0.045);
  display: flex;
  flex-direction: column;
}}
.card.grow {{ flex: 1; }}
.card-head {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 4mm;
  border-bottom: 0.45mm solid #E5ECE9;
  padding-bottom: 2.5mm;
  margin-bottom: 4mm;
}}
.kicker {{
  font-size: 11.2pt;
  font-weight: 800;
  letter-spacing: 1.35pt;
  text-transform: uppercase;
  color: #0B7A6B;
}}
.kicker.red {{ color: #C84B31; }}
.kicker.blue {{ color: #3B5978; }}
h2 {{
  margin: 1mm 0 0;
  font-family: Georgia, "Iowan Old Style", serif;
  font-size: 22.8pt;
  font-weight: 700;
  line-height: 1.12;
  color: #0D2330;
}}
.subnote {{
  font-size: 11.4pt;
  color: #526875;
  font-weight: 600;
  white-space: nowrap;
  flex-shrink: 0;
}}
p {{
  margin: 0 0 3.2mm;
  font-size: 13.8pt;
  line-height: 1.36;
  color: #213744;
}}
p:last-child {{ margin-bottom: 0; }}
code {{
  font-family: Menlo, "SF Mono", monospace;
  font-size: 0.9em;
  background: #F1F5F4;
  padding: 0.3mm 1.2mm;
  border-radius: 1mm;
  color: #0F3944;
}}

/* TABLES */
table {{ width: 100%; border-collapse: collapse; }}
.ex-table th, .ex-table td {{
  padding: 2.6mm 2.2mm;
  font-size: 12.8pt;
  border-bottom: 0.3mm solid #E3E8E6;
  text-align: left;
  vertical-align: middle;
}}
.ex-table th {{
  font-size: 10.6pt;
  text-transform: uppercase;
  letter-spacing: 0.75pt;
  color: #4A636E;
  background: #F4F7F6;
  font-weight: 700;
}}
.tag {{
  display: inline-block;
  padding: 0.6mm 2.1mm;
  border-radius: 1.5mm;
  font-family: Menlo, monospace;
  font-size: 10.6pt;
  font-weight: 700;
  white-space: nowrap;
}}
.tag.yes {{ background: #DCFCE7; color: #166534; }}
.tag.no {{ background: #FEE2E2; color: #991B1B; }}
.tag.unk {{ background: #FEF3C7; color: #92400E; }}
.tag.keep {{ background: #E0F2FE; color: #075985; }}

.rule-grid {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 3mm;
  margin-top: 4mm;
}}
.rule-chip {{
  background: #F7FAF9;
  border: 0.3mm solid #D7E5E1;
  border-left: 1.1mm solid #0B7A6B;
  border-radius: 1.8mm;
  padding: 2.4mm 3.2mm;
  font-size: 11.8pt;
  line-height: 1.3;
  color: #1B3540;
}}
.rule-chip.amber {{ border-left-color: #D97706; background: #FFFBF4; border-color: #ECDFC8; }}
.rule-chip b {{ color: #0D2330; display: block; margin-bottom: 0.6mm; font-size: 12pt; }}

.results-table th, .results-table td {{
  padding: 2.0mm 1.5mm;
  font-size: 11.8pt;
  border-bottom: 0.28mm solid #E5ECE9;
  text-align: right;
  font-family: Menlo, "SF Mono", monospace;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}}
.results-table th {{
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 10.2pt;
  font-weight: 700;
  color: #465E6B;
  background: #F4F7F6;
  border-bottom: 0.5mm solid #C5D2CE;
}}
.results-table td:first-child, .results-table th:first-child {{
  text-align: left;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-weight: 600;
  padding-left: 2.2mm;
}}
.results-table tr.hero-row {{
  background: #E6F5F1;
  color: #085A4F;
}}
.results-table tr.hero-row td {{ font-weight: 700; border-top: 0.5mm solid #0B7A6B; border-bottom: 0.5mm solid #0B7A6B; }}
.results-table tr.warn-row td:nth-child(5),
.results-table tr.warn-row td:nth-child(6),
.results-table tr.warn-row td:nth-child(7),
.results-table tr.warn-row td:nth-child(8) {{
  color: #B83B28;
  font-weight: 700;
}}

/* CALLOUTS & MINI GRIDS */
.callout {{
  background: #F2F9F7;
  border-left: 1.4mm solid #0B7A6B;
  border-radius: 0 2mm 2mm 0;
  padding: 3.2mm 4.2mm;
  margin-top: 3.2mm;
  font-size: 12.8pt;
  line-height: 1.35;
  color: #13313D;
}}
.callout.warn {{
  background: #FFF7ED;
  border-left-color: #C84B31;
}}
.two-charts {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4.5mm;
  align-items: center;
}}
.timeline-box {{
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 3.5mm;
  background: #FAF6EE;
  border: 0.35mm solid #E5D9C3;
  border-radius: 2.5mm;
  padding: 3.2mm 4.2mm;
  margin-top: 3mm;
}}
.timeline-box .step-k {{
  font-family: Menlo, monospace;
  font-size: 10.2pt;
  font-weight: 700;
  color: #9A3412;
  margin-bottom: 0.8mm;
}}
.timeline-box .step-v {{
  font-size: 11.6pt;
  line-height: 1.28;
  color: #293842;
}}
.takeaway-list {{
  margin: 0;
  padding-left: 4.8mm;
  display: flex;
  flex-direction: column;
  gap: 2.4mm;
}}
.takeaway-list li {{
  font-size: 12.7pt;
  line-height: 1.33;
  color: #1E3440;
}}
.bonus-pill {{
  margin-top: 3.5mm;
  background: #E6F5F1;
  border: 0.38mm solid #89D5C6;
  border-left: 1.4mm solid #0B7A6B;
  border-radius: 2mm;
  padding: 2.8mm 3.8mm;
  font-size: 11.9pt;
  line-height: 1.32;
  color: #085A4F;
}}
.muted {{ color: #556C78; font-size: 11.3pt; line-height: 1.28; margin-top: 2.5mm; }}

/* FOOTER */
footer {{
  height: 22mm;
  background: #0C2330;
  color: #B7D2DC;
  padding: 0 18mm;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 10.4pt;
  border-top: 0.7mm solid #1E4457;
}}
footer .refs {{
  line-height: 1.35;
  max-width: 66%;
}}
footer .meta-right {{
  text-align: right;
  font-family: Menlo, monospace;
  font-size: 9.8pt;
  color: #99F6E4;
  line-height: 1.42;
  white-space: nowrap;
}}
</style>
</head>
<body>
<main>

<!-- TOP HERO BANNER -->
<header>
  <div>
    <div class="eyebrow">
      <span class="pill">AIMS5701 · XJ10 + HJ12</span>
      <span>Frozen 60-Dialogue Held-Out Benchmark · 787 Probes</span>
    </div>
    <h1>StateLedger: Lifecycle-Aware Memory Updates</h1>
    <p class="subtitle">Separating state-changing from non-state-changing utterances via typed semantic extraction, selective adjudication, and deterministic bitemporal transitions.</p>
  </div>
  <div class="header-right">
    <div class="authors">
      XIAO Ranyu &nbsp;·&nbsp; WANG Hanwei
      <small>Team 56 · AIMS5701 Course Project · Topic XJ10 + HJ12</small>
    </div>
    <div class="kpi-strip">
      <div class="kpi">
        <div class="val">{delta_b3['delta_pp']:+.1f} pp</div>
        <div class="lbl">Held-Out Test vs. B3<br>(95% CI [{delta_b3['ci95_pp'][0]:+.1f}, {delta_b3['ci95_pp'][1]:+.1f}])</div>
      </div>
      <div class="kpi">
        <div class="val">0.0% PRO</div>
        <div class="lbl">0.0% Wrong-Value · 1.0% SMR<br>vs. B3 43.2% PRO / 49.0% Wrong</div>
      </div>
      <div class="kpi amber">
        <div class="val">−{write_save_pct:.0f}% Calls</div>
        <div class="lbl">Selective beats Always ({delta_alw['delta_pp']:+.1f} pp)<br>Only {sl['usage']['adjudicator']['triggers']}/{sl['usage']['adjudicator']['candidate_turns']} turns gated</div>
      </div>
    </div>
  </div>
</header>

<!-- 3-COLUMN CONTENT GRID -->
<div class="body-grid">

  <!-- COLUMN 1: PROBLEM + ARCHITECTURE -->
  <div class="col">
    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker red">1 · Problem &amp; Research Questions</div>
          <h2>Memory Fails in Two Opposite Directions</h2>
        </div>
        <span class="subnote">RQ1 Accuracy · RQ2 Cost</span>
      </div>
      <p>Long-horizon agents fail via both <strong>under-updating</strong> (using superseded facts) and <strong>over-updating</strong> (falsely invalidating still-valid facts due to recollections, hypotheticals, or third-party mentions). Even when a claim stops holding, <em>world changes</em> and <em>evidence revisions</em> imply opposite historical answers:</p>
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
        <strong>Core Hypothesis:</strong> Classifying utterance semantics (M1) and executing <em>deterministic</em> lifecycle transitions reduces false invalidation without increasing stale misuse (<strong>RQ1</strong>), while gating LLM adjudication to ambiguous/conflicting turns lowers write cost (<strong>RQ2</strong>).
      </div>
    </div>

    <div class="card grow">
      <div class="card-head">
        <div>
          <div class="kicker">2 · StateLedger Architecture</div>
          <h2>Typed Extraction + Deterministic Ledger</h2>
        </div>
        <span class="subnote">M1 · M3 · M4</span>
      </div>
      {arch_svg}
      <div class="rule-grid">
        <div class="rule-chip">
          <b>Bitemporal Auditability</b>
          Stores <code>[valid_from, valid_to)</code> + <code>recorded_date</code> + <code>source_turn</code>. Zero silent deletes; full transition audit log.
        </div>
        <div class="rule-chip">
          <b>Deterministic Calendar Math</b>
          Resolves relative dates (“about a week ago”) via exact Python date offsets instead of error-prone 4B mental math.
        </div>
        <div class="rule-chip amber">
          <b>Principled M4 Selective Gate</b>
          Invokes LLM adjudication <em>only</em> on implicit clues, low confidence, active conflicts, or retraction mismatches.
        </div>
        <div class="rule-chip">
          <b>MemTrapBench Minimal M3 Read</b>
          Passes only the single intent-filtered target record + premise verdict, cutting dev generation errors from 23 → 0.
        </div>
      </div>
    </div>
  </div>

  <!-- COLUMN 2: MAIN RESULTS + TWO-AXIS FRONTIER -->
  <div class="col">
    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker">3 · Frozen Held-Out Test Benchmark · LedgerDial v2</div>
          <h2>StateLedger Beats All 8 Baselines on 60 Held-Out Dialogues</h2>
        </div>
        <span class="subnote">60 dialogues · 787 probes · 95% CI</span>
      </div>
      {bars_svg}
      <table class="results-table" style="margin-top:2.8mm">
        <thead>
          <tr>
            <th>Method (Frozen · Shared Qwen3-4B)</th>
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
      <p class="muted">Frozen at commit <code>8c110a5</code> after dev tuning (dev: <strong>{dev_sl:.1f}%</strong>). All 9 methods share <code>Qwen3-4B-Instruct-2507</code> (4-bit MLX, temp=0), <code>BAAI/bge-m3</code> embedding, and <code>gemini-3.1-flash-lite</code> judge. CIs use 10k dialogue-clustered bootstrap draws.</p>
    </div>

    <div class="card grow">
      <div class="card-head">
        <div>
          <div class="kicker red">4 · Dual-Error Safety Frontier &amp; Ablation Proof</div>
          <h2>Both Typed Semantics AND Deterministic Execution Are Required</h2>
        </div>
        <span class="subnote">Answer &amp; Ledger Error Planes</span>
      </div>
      <div class="two-charts">
        <div>{frontier_svg}</div>
        <div>{ledger_svg}</div>
      </div>
      <div class="callout warn">
        <strong>Headline Ablation (−DetExec vs. StateLedger on 60 Held-Out Dialogues):</strong> Giving the 4B LLM the <em>exact same M1 semantic event labels</em> while letting it edit version JSON directly (<code>−DetExec</code>) yields <strong>{ab['overall_acc']:.1f}%</strong> accuracy, <strong>{ab['ledger']['fir']:.1f}% FIR</strong> (<strong>{ab['ledger']['distractor_fir']:.1f}%</strong> on distractors!), and <strong>{ab['ledger']['mur']:.1f}% MUR</strong> — losing <strong>{delta_ab['delta_pp']:.1f} pp</strong> (95% CI [{delta_ab['ci95_pp'][0]:+.1f}, {delta_ab['ci95_pp'][1]:+.1f}]) to deterministic execution.
      </div>
    </div>
  </div>

  <!-- COLUMN 3: GENERALIZATION + RQ2/EXTERNAL + TAKEAWAYS -->
  <div class="col">
    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker">5 · Unseen Phrasing Generalization &amp; Error Attribution</div>
          <h2>Consistent Gains Across Direct, Conv &amp; Unseen Indirect Styles</h2>
        </div>
        <span class="subnote">3 styles × 20 · 787 probes</span>
      </div>
      {probes_svg}
      <div class="timeline-box">
        <div>
          <div class="step-k">GENERATION · {gen_err}/787</div>
          <div class="step-v"><strong>99.7%</strong> M3 generation fidelity (only {gen_err} gen/judge errors across 787 probes).</div>
        </div>
        <div>
          <div class="step-k">TEMPORAL · {tmp_err}/787</div>
          <div class="step-v">As-of date accuracy <strong>83.7%</strong> vs. FullCtx 52.3%, RAG 26.7%, B3 47.7%.</div>
        </div>
        <div>
          <div class="step-k">EXTRACTION · {ext_err}/787</div>
          <div class="step-v"><strong>69%</strong> ({ind_ext}/{ext_err}) occur in unseen <em>indirect</em> clues; only 2 in <em>direct</em>.</div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker blue">6 · RQ2 Cost &amp; External Checks (STALE + LongMemEval)</div>
          <h2>Gated Adjudication Wins on Cost; Open Schema Is Next Frontier</h2>
        </div>
        <span class="subnote">RQ2 + Transfer Checks</span>
      </div>
      {rq2_svg}
    </div>

    <div class="card grow">
      <div class="card-head">
        <div>
          <div class="kicker">7 · Scientific Takeaways &amp; Honest Boundary Conditions</div>
          <h2>What Works Decisively — And Where Boundaries Lie</h2>
        </div>
        <span class="subnote">Zero Cherry-Picking</span>
      </div>
      <ul class="takeaway-list">
        <li><strong>RQ1 confirmed on 60 frozen held-out dialogues:</strong> StateLedger reaches <strong>{sl['overall_acc']:.1f}%</strong> — beating B3 by <strong>{delta_b3['delta_pp']:+.1f} pp</strong>, RAG by <strong>+14.0 pp</strong>, and Full Context by <strong>{delta_fc['delta_pp']:+.1f} pp</strong>, with <strong>0.0% Wrong-Value</strong>, <strong>0.0% PRO</strong>, and <strong>1.0% SMR</strong>.</li>
        <li><strong>RQ2 selective gating beats unconditional adjudication:</strong> Gating only <strong>9.9%</strong> of candidate turns cuts write calls <strong>−38.4%</strong> AND significantly outperforms Always-Adjudicate (<strong>90.0% vs. 89.3%</strong>, CI [{delta_alw['ci95_pp'][0]:+.2f}, {delta_alw['ci95_pp'][1]:+.2f}]) by avoiding spurious second-guessing on clear turns.</li>
        <li><strong>Honest external boundary (LongMemEval KU, n=78):</strong> Without a fixed slot schema, naive open-key extraction scores <strong>{lme['methods']['stateledger_open']['acc']:.1f}%</strong> vs. RAG <strong>{lme['methods']['rag']['acc']:.1f}%</strong> and FullCtx <strong>{lme['methods']['full_context']['acc']:.1f}%</strong> — directly replicating Deng &amp; Sinchaisri [5] and motivating hybrid RAG + schema-normalized M2 future work.</li>
      </ul>
      <div class="bonus-pill">
        <strong>3-Way Existence Mastery (Held-Out Test, 121 probes):</strong> <code>temporal_negation</code> <b>100%</b> · <code>ever_after_negation</code> <b>95%</b> · <code>correction</code> <b>100%</b> · <code>ever_after_correction</code> <b>100%</b> · <code>evidence_withdrawal</code> <b>100%</b> · <code>premise</code> <b>98.7%</b> (78/79).
      </div>
    </div>
  </div>

</div>

<!-- FOOTER -->
<footer>
  <div class="refs">
    <strong>References:</strong> [1] Chao et al., <em>STALE / CUPMem</em>, arXiv:2605.06527 (2026) · [2] Wu et al., <em>LongMemEval</em>, ICLR 2025 · [3] Chhikara et al., <em>Mem0</em>, arXiv:2504.19413 · [4] Rasmussen et al., <em>Zep/Graphiti</em>, arXiv:2501.13956 · [5] Deng &amp; Sinchaisri, <em>Stale, Misattributed, or Late</em>, arXiv:2610.10265 · [6] Sun &amp; He, <em>StateAuditor</em>, arXiv:2608.01619 · [7] <em>Memory Trust Gap</em>, arXiv:2609.01852.
  </div>
  <div class="meta-right">
    Backbone: Qwen3-4B-Instruct-2507 (4-bit MLX) · Embed: BAAI/bge-m3 · Judge: gemini-3.1-flash-lite<br>
    Artifacts: results/ledgerdial_test/eval_summary.json · results/longmemeval_ku/ · results/stale50_{{full_context,cupmem}}/
  </div>
</footer>

</main>
</body>
</html>
"""
    out_html = ROOT / "docs/poster/stateledger.html"
    out_html.write_text(doc, encoding="utf-8")
    print(f"Wrote final A1 poster HTML -> {out_html} ({len(doc):,} bytes)")


if __name__ == "__main__":
    main()
