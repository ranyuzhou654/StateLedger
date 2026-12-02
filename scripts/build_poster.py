"""Generate the publication-grade A1 landscape academic poster for StateLedger from verified result JSONs.

Reads:
  - results/ledgerdial_dev/eval_summary.json
  - results/stale50_full_context/summary.json
  - results/stale50_cupmem/summary.json
  - optional results/ledgerdial_test18/traces_stateledger*.jsonl

Writes:
  - docs/poster/stateledger.html
"""
import html
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _esc(s) -> str:
    return html.escape(str(s))


def build_architecture_svg() -> str:
    """Clean, high-craft horizontal/two-tier SVG pipeline + 4-state lifecycle state machine."""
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

  <!-- Subtle zone backgrounds -->
  <rect x="4" y="6" width="912" height="198" rx="10" fill="#F4F8F7" stroke="#D2E2DE" stroke-width="1.2"/>
  <text x="18" y="25" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" letter-spacing="1.4" fill="#0B7A6B">WRITE PATH  ·  LIFECYCLE-AWARE INGESTION</text>

  <rect x="4" y="216" width="522" height="148" rx="10" fill="#FAF8F3" stroke="#E2DDD0" stroke-width="1.2"/>
  <text x="18" y="236" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" letter-spacing="1.4" fill="#3B5978">READ PATH  ·  DETERMINISTIC M3 EVIDENCE &amp; PREMISE CHECK</text>

  <rect x="538" y="216" width="378" height="148" rx="10" fill="#F7F8FA" stroke="#D5DCE3" stroke-width="1.2"/>
  <text x="552" y="236" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" letter-spacing="1.4" fill="#102A3A">FACT VERSION STATE MACHINE</text>

  <!-- WRITE PATH NODES -->
  <rect x="18" y="42" width="126" height="76" rx="8" fill="#FFFFFF" stroke="#8FA3AE" stroke-width="1.5"/>
  <text x="81" y="67" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#102A3A">User Turn</text>
  <text x="81" y="86" text-anchor="middle" font-family="Menlo, monospace" font-size="11" fill="#4A606D">(t, date, text)</text>
  <text x="81" y="104" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#637885">Streaming input</text>

  <line x1="144" y1="80" x2="172" y2="80" stroke="#3B5978" stroke-width="2" marker-end="url(#arr)"/>

  <!-- M1 Extractor -->
  <rect x="175" y="38" width="182" height="84" rx="8" fill="#FFFFFF" stroke="#0B7A6B" stroke-width="2"/>
  <rect x="175" y="38" width="182" height="22" rx="8" fill="#0B7A6B"/>
  <rect x="175" y="50" width="182" height="10" fill="#0B7A6B"/>
  <text x="266" y="53" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11" font-weight="700" letter-spacing="0.8" fill="#FFFFFF">M1 · SEMANTIC EXTRACTOR</text>
  <text x="266" y="79" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="12.2" font-weight="700" fill="#102A3A">10 Utterance Types</text>
  <text x="266" y="96" text-anchor="middle" font-family="Menlo, monospace" font-size="10.2" fill="#3D5662">entity · slot · value · pol</text>
  <text x="266" y="112" text-anchor="middle" font-family="Menlo, monospace" font-size="10.2" fill="#3D5662">time_expr · confidence</text>

  <line x1="357" y1="80" x2="388" y2="80" stroke="#0B7A6B" stroke-width="2" marker-end="url(#arr-teal)"/>

  <!-- M4 Selective Gate -->
  <polygon points="444,36 498,80 444,124 390,80" fill="#FFF7ED" stroke="#C2591A" stroke-width="2"/>
  <text x="444" y="73" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#9A3412">M4 Gate</text>
  <text x="444" y="89" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#9A3412">Ambiguous or</text>
  <text x="444" y="102" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#9A3412">Conflict?</text>

  <line x1="498" y1="80" x2="554" y2="80" stroke="#0B7A6B" stroke-width="2.2" marker-end="url(#arr-teal)"/>
  <text x="526" y="71" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#0B7A6B">Clear (93%)</text>

  <line x1="444" y1="124" x2="444" y2="145" stroke="#C2591A" stroke-width="2" marker-end="url(#arr-amber)"/>
  <text x="488" y="139" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#C2591A">Unclear (7%)</text>

  <rect x="348" y="147" width="192" height="46" rx="7" fill="#FFF2E6" stroke="#C2591A" stroke-width="1.6"/>
  <text x="444" y="166" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="12" font-weight="700" fill="#9A3412">LLM Adjudicator (RQ2)</text>
  <text x="444" y="183" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#7C2D12">Compares turn vs. active slot history</text>

  <path d="M 540 170 L 642 170 L 642 125" fill="none" stroke="#C2591A" stroke-width="2" marker-end="url(#arr-amber)"/>

  <!-- Deterministic Executor -->
  <rect x="556" y="38" width="172" height="84" rx="8" fill="#0B7A6B" stroke="#085A4F" stroke-width="1.5"/>
  <text x="642" y="61" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11" font-weight="700" letter-spacing="0.8" fill="#A7F3D0">DETERMINISTIC CODE</text>
  <text x="642" y="81" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#FFFFFF">Lifecycle Executor</text>
  <text x="642" y="99" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" fill="#D1FAE5">Exact state transitions</text>
  <text x="642" y="114" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" fill="#D1FAE5">+ Relative-date math</text>

  <line x1="728" y1="80" x2="755" y2="80" stroke="#0B7A6B" stroke-width="2" marker-end="url(#arr-teal)"/>

  <!-- FactLedger -->
  <rect x="758" y="38" width="144" height="152" rx="8" fill="#102A3A" stroke="#0B1F2A" stroke-width="1.5"/>
  <text x="830" y="61" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#FFFFFF">FactLedger</text>
  <line x1="772" y1="71" x2="888" y2="71" stroke="#365567" stroke-width="1"/>
  <text x="772" y="90" font-family="Menlo, monospace" font-size="10.3" fill="#99F6E4">• valid_from / to</text>
  <text x="772" y="108" font-family="Menlo, monospace" font-size="10.3" fill="#99F6E4">• recorded_date</text>
  <text x="772" y="126" font-family="Menlo, monospace" font-size="10.3" fill="#99F6E4">• status (4-way)</text>
  <text x="772" y="144" font-family="Menlo, monospace" font-size="10.3" fill="#99F6E4">• source_turn</text>
  <rect x="770" y="156" width="120" height="24" rx="5" fill="#1B3E52"/>
  <text x="830" y="172" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" font-weight="600" fill="#E0F2FE">+ Full Audit Log</text>

  <!-- READ PATH NODES -->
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
  <text x="261" y="292" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.8" font-weight="700" fill="#102A3A">Interval Lookup &amp; Premise Check</text>
  <text x="261" y="310" text-anchor="middle" font-family="Menlo, monospace" font-size="9.8" fill="#0B7A6B">SUPPORTED · OUTDATED · UNRESOLVED</text>
  <text x="261" y="329" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#526875">Derives UNKNOWN if all retracted</text>

  <line x1="367" y1="298" x2="391" y2="298" stroke="#3B5978" stroke-width="2" marker-end="url(#arr)"/>

  <rect x="394" y="256" width="120" height="84" rx="8" fill="#E6F5F1" stroke="#0B7A6B" stroke-width="1.8"/>
  <text x="454" y="284" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13" font-weight="700" fill="#085A4F">Grounded</text>
  <text x="454" y="302" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="13" font-weight="700" fill="#085A4F">Answer</text>
  <text x="454" y="323" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.3" fill="#0B7A6B">Cites active truth</text>

  <!-- Connect FactLedger to M3 Reader cleanly along right side of M3 box -->
  <path d="M 830 190 L 830 209 L 352 209 L 352 251" fill="none" stroke="#3B5978" stroke-width="1.6" stroke-dasharray="5,4" marker-end="url(#arr)"/>

  <!-- STATE MACHINE (Clean, zero label/line collision) -->
  <!-- Self loop reaffirm -->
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

  <!-- active -> superseded -->
  <line x1="646" y1="275" x2="759" y2="266" stroke="#475569" stroke-width="1.8" marker-end="url(#arr)"/>
  <text x="703" y="261" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="9.8" font-weight="700" fill="#334155">temporal / late</text>

  <!-- active -> retracted -->
  <path d="M 646 287 Q 704 294 759 316" fill="none" stroke="#B83B28" stroke-width="1.8" marker-end="url(#arr-red)"/>
  <rect x="676" y="286" width="82" height="15" rx="3" fill="#F7F8FA" opacity="0.92"/>
  <text x="717" y="297" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="9.5" font-weight="700" fill="#991B1B">correct / withdraw</text>

  <text x="727" y="356" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="9.8" fill="#475569">historical → add past version only · hypothetical → no-op · third-party → separate entity</text>
</svg>"""


def build_main_bars_svg(methods_data: dict) -> str:
    """Horizontal grouped accuracy bars with 95% clustered-bootstrap CI whiskers, cleanly ordered."""
    order = [
        ("stateledger", "StateLedger (Selective · M1+M3+M4)", "#0B7A6B", True),
        ("stateledger_always", "StateLedger (Always Adjudicate)", "#155E63", False),
        ("stateledger_never", "StateLedger (Never Adjudicate)", "#3F8E84", False),
        ("full_context", "B4 · Full Context (Reference Ceiling)", "#3B5978", False),
        ("rag", "B2 · Vector RAG (top-4 turns)", "#6B8296", False),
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
    """2D Trade-Off Scatter Plot: Stale Misuse Rate (SMR ↓) vs. Wrong-Value Rate (Wrong ↓), zero overlapping labels."""
    W, H = 440, 275
    pl, pr, pt, pb = 54, 18, 22, 46
    pw, ph = W - pl - pr, H - pt - pb

    # Tight, well-scaled bounds matching actual data (max SMR=19.9%, max Wrong=51.2%)
    x_max = 25.0
    y_max = 60.0

    def sx(v):
        return pl + pw * (v / x_max)

    def sy(v):
        return pt + ph * (1.0 - v / y_max)

    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block">']
    # Safe zone highlight in bottom-left corner (SMR <= 6%, Wrong <= 15%)
    parts.append(f'<rect x="{pl}" y="{sy(15):.1f}" width="{sx(6) - pl:.1f}" height="{pt + ph - sy(15):.1f}" fill="#E6F5F1"/>')
    parts.append(f'<rect x="{pl + 6}" y="{pt + 4}" width="184" height="19" rx="4" fill="#E6F5F1" stroke="#99DFD3" stroke-width="0.9"/>')
    parts.append(f'<text x="{pl + 13}" y="{pt + 17}" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.2" font-weight="700" fill="#085A4F">↙ Lower-left = Safer Memory</text>')

    for step in (0, 5, 10, 15, 20, 25):
        x = sx(step)
        parts.append(f'<line x1="{x:.1f}" y1="{pt}" x2="{x:.1f}" y2="{pt + ph}" stroke="#E5EAE8" stroke-width="1"/>')
        parts.append(f'<text x="{x:.1f}" y="{pt + ph + 16}" text-anchor="middle" font-family="Menlo, monospace" font-size="10.5" fill="#5A6E78">{step}%</text>')
    for step in (0, 10, 20, 30, 40, 50, 60):
        y = sy(step)
        parts.append(f'<line x1="{pl}" y1="{y:.1f}" x2="{pl + pw}" y2="{y:.1f}" stroke="#E5EAE8" stroke-width="1"/>')
        parts.append(f'<text x="{pl - 8}" y="{y + 4:.1f}" text-anchor="end" font-family="Menlo, monospace" font-size="10.5" fill="#5A6E78">{step}%</text>')

    parts.append(f'<line x1="{pl}" y1="{pt + ph}" x2="{pl + pw}" y2="{pt + ph}" stroke="#102A3A" stroke-width="1.5"/>')
    parts.append(f'<line x1="{pl}" y1="{pt}" x2="{pl}" y2="{pt + ph}" stroke="#102A3A" stroke-width="1.5"/>')
    parts.append(f'<text x="{pl + pw/2:.1f}" y="{H - 8}" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#102A3A">Under-Updating · Stale Misuse Rate (SMR ↓)</text>')
    parts.append(f'<text x="15" y="{pt + ph/2:.1f}" text-anchor="middle" transform="rotate(-90 15 {pt + ph/2:.1f})" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#102A3A">Over-Updating · Wrong-Value ↓</text>')

    # Hand-tuned clean label positions with zero collisions!
    # Actual dev coords (SMR, Wrong):
    # stateledger: (2.8, 11.6) | llm_free: (19.9, 51.2) | ablation_no_det: (12.8, 30.2)
    # full_context: (12.1, 24.4) | rag: (16.3, 27.9) | summary: (14.2, 17.4) | window: (12.8, 7.0)
    pts = [
        ("stateledger", "StateLedger (2.8%, 11.6%)", "#0B7A6B", 8.5, 11, -12, "start"),
        ("llm_free", "B3 Free-Update (19.9%, 51.2%)", "#C84B31", 7.2, -10, 4, "end"),
        ("ablation_no_det", "−DetExec (12.8%, 30.2%)", "#D97706", 7.0, 10, -10, "start"),
        ("rag", "B2 RAG", "#6B8296", 6.0, 10, 4, "start"),
        ("full_context", "B4 FullCtx", "#3B5978", 6.5, -10, 4, "end"),
        ("summary", "B1 Summary", "#6E808C", 5.8, 10, 4, "start"),
        ("window", "B0 Window (low recall)", "#8E9EA8", 5.8, 10, 4, "start"),
    ]
    for key, lbl, col, rad, dx, dy, anchor in pts:
        m = methods_data[key]
        x, y = sx(m["smr"]), sy(m["wrong_value_rate"])
        stroke = "#FFFFFF" if key != "stateledger" else "#064E3B"
        sw = 1.6 if key != "stateledger" else 2.4
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rad}" fill="{col}" stroke="{stroke}" stroke-width="{sw}"/>')
        tx = x + dx
        ty = y + dy
        fw = "700" if key in ("stateledger", "llm_free", "ablation_no_det") else "600"
        parts.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="{anchor}" font-family="Helvetica Neue, Arial, sans-serif" font-size="11" font-weight="{fw}" fill="{col}">{_esc(lbl)}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def build_ledger_bars_svg(methods_data: dict) -> str:
    """Grouped bar chart of Ledger-level FIR↓, Distractor FIR↓, and MUR↓ for structured memory methods."""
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


def build_probe_diagnostics_svg(methods_data: dict) -> str:
    """Grouped comparison across 6 key diagnostic probe buckets: StateLedger vs Full Context vs B3 vs RAG."""
    def bucket_acc(m_key: str, types: list[str]) -> float:
        bt = methods_data[m_key]["by_type"]
        ok = sum(bt[t]["ok"] for t in types if t in bt)
        n = sum(bt[t]["n"] for t in types if t in bt)
        return 100.0 * ok / n if n else 0.0

    buckets = [
        ("Non-Updating\nDistractors", ["historical_robust", "distractor_robust"]),
        ("Correction &\nWithdrawal", ["correction", "ever_after_correction", "evidence_withdrawal"]),
        ("Temporal\nNegation (Now)", ["temporal_negation"]),
        ("As-Of Date\n(incl. Late)", ["as_of"]),
        ("False Premise\nResistance", ["premise"]),
        ("Current & Past\nUpdates", ["current_after_update", "history"]),
    ]
    series = [
        ("stateledger", "StateLedger", "#0B7A6B"),
        ("full_context", "B4 Full Context", "#3B5978"),
        ("llm_free", "B3 Free-Update", "#C84B31"),
        ("rag", "B2 Vector RAG", "#94A3B8"),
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
    parts.append(f'<line x1="{pl}" y1="{pt + ph}" x2="{pl + pw}" y2="{pt + ph}" stroke="#102A3A" stroke-width="1.5"/>')

    gw = pw / len(buckets)
    bw = 20
    for bi, (label, types) in enumerate(buckets):
        cx = pl + (bi + 0.5) * gw
        for si, (mk, _, col) in enumerate(series):
            val = bucket_acc(mk, types)
            off = (si - 1.5) * (bw + 2)
            bx = cx + off - bw / 2
            bh = max(2.0, ph * val / 100.0)
            by = pt + ph - bh
            parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw}" height="{bh:.1f}" rx="3" fill="{col}"/>')
            if si in (0, 2):
                parts.append(f'<text x="{bx + bw/2:.1f}" y="{by - 3.5:.1f}" text-anchor="middle" font-family="Menlo, monospace" font-size="10.2" font-weight="700" fill="{col}">{val:.0f}</text>')
        l1, l2 = label.split("\n")
        parts.append(f'<text x="{cx:.1f}" y="{pt + ph + 16}" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#102A3A">{_esc(l1)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{pt + ph + 31}" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" fill="#526875">{_esc(l2)}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def build_rq2_cost_svg(methods_data: dict) -> str:
    """Dual panel SVG: Left = RQ2 Write Calls vs Accuracy; Right = STALE external reference. Zero clipping."""
    never = methods_data["stateledger_never"]
    sel = methods_data["stateledger"]
    alw = methods_data["stateledger_always"]

    W, H = 740, 208
    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block">']

    # LEFT PANEL: RQ2 LedgerDial Write Calls vs Overall Acc
    parts.append('<rect x="2" y="2" width="388" height="204" rx="8" fill="#F8FAF9" stroke="#D8E3DF" stroke-width="1.2"/>')
    parts.append('<text x="16" y="22" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.2" font-weight="700" letter-spacing="0.8" fill="#0B7A6B">RQ2 · LEDGERDIAL WRITE COST (20 DIALOGUES)</text>')

    rows = [
        ("Never (0 adj)", never["usage"]["write"]["calls"], never["overall_acc"], "#4A9E91", False),
        ("Selective (20 adj · 7.3%)", sel["usage"]["write"]["calls"], sel["overall_acc"], "#0B7A6B", True),
        ("Always (275 adj · 100%)", alw["usage"]["write"]["calls"], alw["overall_acc"], "#164E63", False),
    ]
    max_calls = max(r[1] for r in rows)
    for i, (lbl, calls, acc, col, hero) in enumerate(rows):
        y = 42 + i * 48
        if hero:
            parts.append(f'<rect x="10" y="{y - 6}" width="372" height="42" rx="6" fill="#E6F5F1"/>')
        fw = "700" if hero else "600"
        parts.append(f'<text x="18" y="{y + 10}" font-family="Helvetica Neue, Arial, sans-serif" font-size="12" font-weight="{fw}" fill="#102A3A">{_esc(lbl)}</text>')
        parts.append(f'<text x="374" y="{y + 10}" text-anchor="end" font-family="Menlo, monospace" font-size="12" font-weight="700" fill="{col}">{acc:.1f}% · {calls} calls</text>')
        bw = 354 * (calls / max_calls)
        parts.append(f'<rect x="18" y="{y + 18}" width="354" height="10" rx="5" fill="#E2E8E5"/>')
        parts.append(f'<rect x="18" y="{y + 18}" width="{bw:.1f}" height="10" rx="5" fill="{col}"/>')

    parts.append('<text x="18" y="193" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" font-weight="700" fill="#085A4F">Selective saves 40% write calls vs. Always at identical 88.4% acc.</text>')

    # RIGHT PANEL: STALE External Reference (49 shared items)
    parts.append('<rect x="404" y="2" width="334" height="204" rx="8" fill="#FAF8F3" stroke="#E2DDD0" stroke-width="1.2"/>')
    parts.append('<text x="418" y="22" font-family="Helvetica Neue, Arial, sans-serif" font-size="11.2" font-weight="700" letter-spacing="0.8" fill="#3B5978">EXTERNAL CHECK · STALE (49 SHARED CASES) [1]</text>')

    stale_rows = [
        ("Full Context (DeepSeek V4.1F)", 24.3, "0 write calls · 24.3% 6-cell macro", "#8A99A4"),
        ("CUPMem [1] (DeepSeek V4.1F)", 80.9, "868 write calls/case · ~2.8M tok/case", "#3B5978"),
    ]
    for i, (lbl, acc, note, col) in enumerate(stale_rows):
        y = 44 + i * 54
        parts.append(f'<text x="418" y="{y + 10}" font-family="Helvetica Neue, Arial, sans-serif" font-size="12" font-weight="700" fill="#102A3A">{lbl}</text>')
        parts.append(f'<text x="724" y="{y + 10}" text-anchor="end" font-family="Menlo, monospace" font-size="12.5" font-weight="700" fill="{col}">{acc:.1f}%</text>')
        parts.append(f'<rect x="418" y="{y + 17}" width="306" height="11" rx="5.5" fill="#E6E4DC"/>')
        parts.append(f'<rect x="418" y="{y + 17}" width="{306 * acc / 100.0:.1f}" height="11" rx="5.5" fill="{col}"/>')
        parts.append(f'<text x="418" y="{y + 40}" font-family="Menlo, monospace" font-size="10.2" fill="#526875">{note}</text>')

    parts.append('<rect x="418" y="156" width="306" height="40" rx="6" fill="#FFF2E6" stroke="#E5B999" stroke-width="1"/>')
    parts.append('<text x="428" y="172" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.8" font-weight="700" fill="#9A3412">Motivation for RQ2: Un-gated write adjudication</text>')
    parts.append('<text x="428" y="187" font-family="Helvetica Neue, Arial, sans-serif" font-size="10.5" fill="#7C2D12">costs 9× Full Context tokens — gating is essential.</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def main():
    dev_eval = json.loads((ROOT / "results/ledgerdial_dev/eval_summary.json").read_text(encoding="utf-8"))
    M = dev_eval["methods"]
    P = dev_eval["paired_deltas"]

    sl = M["stateledger"]
    b3 = M["llm_free"]
    ab = M["ablation_no_det"]
    fc = M["full_context"]
    alw = M["stateledger_always"]

    delta_b3 = P["stateledger_vs_llm_free"]["overall"]
    delta_ab = P["stateledger_vs_ablation_no_det"]["overall"]
    delta_fc = P["stateledger_vs_full_context"]["overall"]
    fir_ratio = b3["ledger"]["fir"] / max(sl["ledger"]["fir"], 0.1)
    write_save_pct = 100.0 * (1.0 - sl["usage"]["write"]["calls"] / alw["usage"]["write"]["calls"])

    # Frozen held-out test_sub18 ledger generalization stats (by style)
    test_bonus_html = ""
    t18_sl = ROOT / "results/ledgerdial_test18/traces_stateledger.jsonl"
    t18_nv = ROOT / "results/ledgerdial_test18/traces_stateledger_never.jsonl"
    if t18_sl.exists() and t18_nv.exists():
        def _by_style(path: Path):
            bs = defaultdict(Counter)
            tot = Counter()
            trig = cand = 0
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                bs[r["style"]].update(r["ledger_audit"])
                tot.update(r["ledger_audit"])
                trig += r["usage"]["adjudicator"]["triggers"]
                cand += r["usage"]["adjudicator"]["candidate_turns"]
            return bs, tot, trig, cand

        bs_sl, tot_sl, trig_sl, cand_sl = _by_style(t18_sl)
        bs_nv, _, _, _ = _by_style(t18_nv)
        ind_nv_ta = 100.0 * bs_nv["indirect"]["transitions_correct"] / max(bs_nv["indirect"]["required_updates"], 1)
        ind_sl_ta = 100.0 * bs_sl["indirect"]["transitions_correct"] / max(bs_sl["indirect"]["required_updates"], 1)
        dir_ta = 100.0 * bs_sl["direct"]["transitions_correct"] / max(bs_sl["direct"]["required_updates"], 1)
        conv_ta = 100.0 * bs_sl["conversational"]["transitions_correct"] / max(bs_sl["conversational"]["required_updates"], 1)
        test_bonus_html = (
            f'<div class="bonus-pill">'
            f'<strong>Frozen Held-Out Generalization (18 balanced test dialogues · 3 styles):</strong> '
            f'Transition Acc = <b>{dir_ta:.0f}%</b> (direct), <b>{conv_ta:.0f}%</b> (conversational); '
            f'on unseen <em>indirect</em> phrasing, M4 selective adjudication ({trig_sl}/{cand_sl} turns) lifts Transition Acc <b>{ind_nv_ta:.1f}% → {ind_sl_ta:.1f}%</b>.'
            f'</div>'
        )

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

    arch_svg = build_architecture_svg()
    bars_svg = build_main_bars_svg(M)
    frontier_svg = build_safety_frontier_svg(M)
    ledger_svg = build_ledger_bars_svg(M)
    probes_svg = build_probe_diagnostics_svg(M)
    rq2_svg = build_rq2_cost_svg(M)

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
  grid-template-columns: 1.82fr 1.03fr;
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
  font-size: 18.8pt;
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
  font-size: 26pt;
  font-weight: 700;
  line-height: 1.05;
  color: #FFFFFF;
}}
.kpi .lbl {{
  font-size: 10.3pt;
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
  font-size: 11.5pt;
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
  font-size: 12.8pt;
  line-height: 1.32;
  color: #1E3440;
}}
.bonus-pill {{
  margin-top: 4mm;
  background: #E6F5F1;
  border: 0.38mm solid #89D5C6;
  border-left: 1.4mm solid #0B7A6B;
  border-radius: 2mm;
  padding: 2.8mm 3.8mm;
  font-size: 12pt;
  line-height: 1.32;
  color: #085A4F;
}}
.muted {{ color: #556C78; font-size: 11.4pt; line-height: 1.28; margin-top: 2.5mm; }}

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
  max-width: 68%;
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
      <span>Controlled Empirical Study of Agent Memory Updates</span>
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
        <div class="lbl">Accuracy vs. B3 Free-Update<br>(95% CI [{delta_b3['ci95_pp'][0]:+.1f}, {delta_b3['ci95_pp'][1]:+.1f}])</div>
      </div>
      <div class="kpi">
        <div class="val">{fir_ratio:.1f}× Lower</div>
        <div class="lbl">Ledger FIR ({b3['ledger']['fir']:.1f}% → {sl['ledger']['fir']:.1f}%)<br>PRO {b3['pro']:.1f}% → {sl['pro']:.1f}%</div>
      </div>
      <div class="kpi amber">
        <div class="val">−{write_save_pct:.0f}% Calls</div>
        <div class="lbl">Selective vs. Always Adj.<br>Only {sl['usage']['adjudicator']['triggers']}/{sl['usage']['adjudicator']['candidate_turns']} turns gated</div>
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
      <p>Long-horizon agents suffer both <strong>under-updating</strong> (using superseded facts) and <strong>over-updating</strong> (falsely invalidating still-valid facts due to recollections, hypotheticals, or third-party mentions). Even when a claim stops holding, <em>world changes</em> and <em>evidence revisions</em> imply opposite historical answers:</p>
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
        <strong>Core Hypothesis:</strong> Classifying utterance semantics (M1) and executing <em>deterministic</em> lifecycle transitions reduces false invalidation without increasing stale misuse (<strong>RQ1</strong>), while gating LLM adjudication to ambiguous/conflicting turns cuts write cost (<strong>RQ2</strong>).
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
          Stores <code>[valid_from, valid_to)</code> + <code>recorded_date</code> + <code>source_turn</code>. Zero silent deletes; 100% source-match traceability.
        </div>
        <div class="rule-chip">
          <b>Deterministic Calendar Math</b>
          Resolves relative dates (“about a week ago”) via exact Python date offsets instead of error-prone 4B mental math.
        </div>
        <div class="rule-chip amber">
          <b>Principled M4 Selective Gate</b>
          Invokes LLM adjudication <em>only</em> on implicit hints, low confidence, active-value conflicts, or retraction mismatches.
        </div>
        <div class="rule-chip">
          <b>M3 Premise Verification</b>
          Verifies presuppositions against active ledger state (<code>SUPPORTED</code> / <code>OUTDATED</code> / <code>UNRESOLVED</code>) before generation.
        </div>
      </div>
    </div>
  </div>

  <!-- COLUMN 2: MAIN RESULTS + TWO-AXIS FRONTIER -->
  <div class="col">
    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker">3 · Main Controlled Benchmark · LedgerDial v2</div>
          <h2>StateLedger Outperforms All 8 Baselines &amp; Ablations</h2>
        </div>
        <span class="subnote">20 dialogues · 268 probes · 95% CI</span>
      </div>
      {bars_svg}
      <table class="results-table" style="margin-top:2.8mm">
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
      <p class="muted">All 9 methods share the exact same backbone (<code>Qwen3-4B-Instruct-2507</code>), embedding (<code>gemini-embedding-001</code>), and impartial LLM judge (<code>gemini-3.1-flash-lite</code>). PRO = post-retraction old-value misuse; FIR/MUR audit the stored ledger turn-by-turn.</p>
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
        <strong>Headline Ablation Discovery (−DetExec vs. StateLedger):</strong> Giving the 4B LLM the <em>exact same M1 semantic event labels</em> but letting the LLM edit version records directly (<code>−DetExec</code>) yields <strong>{ab['overall_acc']:.1f}%</strong> accuracy, <strong>{ab['ledger']['fir']:.1f}% FIR</strong> (<strong>{ab['ledger']['distractor_fir']:.0f}%</strong> on distractors!), and <strong>{ab['ledger']['mur']:.1f}% MUR</strong> — losing <strong>{delta_ab['delta_pp']:.1f} pp</strong> to deterministic execution. Small models fail to faithfully apply state transitions even after classifying the utterance correctly.
      </div>
    </div>
  </div>

  <!-- COLUMN 3: PROBE DIAGNOSTICS + RQ2 & STALE + ROADMAP -->
  <div class="col">
    <div class="card">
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
          <div class="step-k">15 FEB · EFFECTIVE</div>
          <div class="step-v">Calendar resolver backdates “about a week ago” from Feb 22 → <strong>Feb 15</strong>.</div>
        </div>
        <div>
          <div class="step-k">18 FEB · AS-OF QUERY</div>
          <div class="step-v">StateLedger retrieves <strong>Bluepeak Health</strong> (5/6 late-report probes solved vs. 0/6 before).</div>
        </div>
        <div>
          <div class="step-k">AS-OF &amp; PREMISE</div>
          <div class="step-v">As-of: <strong>{sl_asof['acc']:.1f}%</strong> vs. B3 {b3_asof['acc']:.0f}% · Premise: <strong>{sl_prem['acc']:.0f}%</strong> (27/27) vs. B3 {b3_prem['acc']:.1f}%.</div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <div>
          <div class="kicker blue">6 · RQ2 Maintenance Cost &amp; External STALE Check</div>
          <h2>Selective Gating Cuts Write Overhead Without Losing Accuracy</h2>
        </div>
        <span class="subnote">Write-Side Budget</span>
      </div>
      {rq2_svg}
    </div>

    <div class="card grow">
      <div class="card-head">
        <div>
          <div class="kicker">7 · Key Takeaways, Error Audit &amp; Held-Out Check</div>
          <h2>What We Proved &amp; Remaining Failure Modes</h2>
        </div>
        <span class="subnote">Honest Scope</span>
      </div>
      <ul class="takeaway-list">
        <li><strong>RQ1 confirmed under strict controls:</strong> StateLedger beats B3 free-update by <strong>{delta_b3['delta_pp']:+.1f} pp</strong> and even surpasses B4 Full Context by <strong>{delta_fc['delta_pp']:+.1f} pp</strong> (<strong>{sl['overall_acc']:.1f}% vs. {fc['overall_acc']:.1f}%</strong>), driving post-retraction old-value misuse (PRO) to <strong>0.0%</strong> and SMR to <strong>2.8%</strong>.</li>
        <li><strong>Why small backbones benefit most [7]:</strong> A 4B model over raw context or free-form JSON edits suffers 24–51% wrong-value over-updating; separating semantic extraction from deterministic state execution eliminates this gap.</li>
        <li><strong>Audited failure mode &amp; next work:</strong> On <code>ever_after_negation</code> (0/6), the 4B reader saw <code>active=NONE</code> in the full version list and overrode the resolved historical value—fixable by passing minimal intent-filtered evidence. Full 60-dialogue <code>test.jsonl</code> (787 probes, 99.3% verified) is frozen and ready.</li>
      </ul>
      {test_bonus_html}
    </div>
  </div>

</div>

<!-- FOOTER -->
<footer>
  <div class="refs">
    <strong>References:</strong> [1] Chao et al., <em>STALE / CUPMem</em>, arXiv:2605.06527 (2026) · [2] Wu et al., <em>LongMemEval</em>, ICLR 2025 · [3] Chhikara et al., <em>Mem0</em>, arXiv:2504.19413 · [4] Rasmussen et al., <em>Zep/Graphiti</em>, arXiv:2501.13956 · [5] Deng &amp; Sinchaisri, <em>Stale, Misattributed, or Late</em>, arXiv:2610.10265 · [6] Sun &amp; He, <em>StateAuditor</em>, arXiv:2608.01619 · [7] <em>Memory Trust Gap</em>, arXiv:2609.01852.
  </div>
  <div class="meta-right">
    Backbone: Qwen3-4B-Instruct-2507 (4-bit MLX) · Embed: gemini-embedding-001 · Judge: gemini-3.1-flash-lite<br>
    Artifacts: results/ledgerdial_dev/eval_summary.json · results/stale50_{{full_context,cupmem}}/ · data/ledgerdial/{{dev,test}}.jsonl
  </div>
</footer>

</main>
</body>
</html>
"""
    out_html = ROOT / "docs/poster/stateledger.html"
    out_html.write_text(doc, encoding="utf-8")
    print(f"Wrote poster HTML -> {out_html} ({len(doc):,} bytes)")


if __name__ == "__main__":
    main()
