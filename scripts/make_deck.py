"""Builds docs/Healthcare_GraphRAG_Capstone.pptx. Run: .venv/bin/python scripts/make_deck.py  (needs python-pptx)."""
from pathlib import Path
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt, Emu

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs" / "img"
NAVY, BLUE, TEAL, AMBER, RED, GREEN = (RGBColor(0x0F, 0x1B, 0x33), RGBColor(0x2F, 0x6F, 0xE4), RGBColor(0x14, 0x9E, 0x8F),
                                       RGBColor(0xE8, 0x9B, 0x16), RGBColor(0xD6, 0x45, 0x45), RGBColor(0x2E, 0xA0, 0x5C))
INK, MUTED, LIGHT, WHITE = RGBColor(0x1F, 0x29, 0x3D), RGBColor(0x5B, 0x67, 0x7D), RGBColor(0xEE, 0xF2, 0xF8), RGBColor(0xFF, 0xFF, 0xFF)

from PIL import Image
def _crop(src, dst, box):
    im = Image.open(IMG / src); im.crop(box).save(IMG / dst)
_crop("graph3d_query.png", "graph3d_query_crop.png", (20, 112, 1165, 862))
_crop("graph3d_overview.png", "graph3d_overview_crop.png", (20, 112, 1165, 862))
_crop("ops_dashboard.png", "ops_top.png", (0, 0, 1500, 700))

prs = Presentation(); prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H = prs.slide_width, prs.slide_height


def text(slide, x, y, w, h, s, size=16, bold=False, color=INK, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, font="Calibri"):
    tb = slide.shapes.add_textbox(x, y, w, h); tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05); tf.margin_top = tf.margin_bottom = Inches(0.03)
    lines = s if isinstance(s, list) else [s]
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.alignment = align
        r = p.add_run(); r.text = ln; r.font.size = Pt(size); r.font.bold = bold; r.font.color.rgb = color; r.font.name = font
    return tb


def bullets(slide, x, y, w, h, items, size=16, gap=6):
    tb = slide.shapes.add_textbox(x, y, w, h); tf = tb.text_frame; tf.word_wrap = True
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.space_after = Pt(gap)
        head, _, rest = it.partition("||")
        r0 = p.add_run(); r0.text = "▪  "; r0.font.size = Pt(size); r0.font.color.rgb = BLUE; r0.font.name = "Calibri"
        if rest:
            r1 = p.add_run(); r1.text = head; r1.font.bold = True; r1.font.size = Pt(size); r1.font.color.rgb = INK; r1.font.name = "Calibri"
            r2 = p.add_run(); r2.text = rest; r2.font.size = Pt(size); r2.font.color.rgb = INK; r2.font.name = "Calibri"
        else:
            r1 = p.add_run(); r1.text = head; r1.font.size = Pt(size); r1.font.color.rgb = INK; r1.font.name = "Calibri"
    return tb


def box(slide, x, y, w, h, fill, label=None, size=14, color=WHITE, bold=True, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    s = slide.shapes.add_shape(shape, x, y, w, h); s.fill.solid(); s.fill.fore_color.rgb = fill
    if line: s.line.color.rgb = line
    else: s.line.fill.background()
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE: s.adjustments[0] = 0.12
    if label is not None:
        tf = s.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = Inches(0.06)
        lines = label if isinstance(label, list) else [label]
        for i, ln in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.alignment = PP_ALIGN.CENTER
            r = p.add_run(); r.text = ln; r.font.size = Pt(size if i == 0 else size - 2); r.font.bold = bold and i == 0; r.font.color.rgb = color; r.font.name = "Calibri"
    return s


def arrow(slide, x1, y1, x2, y2, color=MUTED, w=2.0):
    c = slide.shapes.add_connector(1, x1, y1, x2, y2); c.line.color.rgb = color; c.line.width = Pt(w)
    ln = c.line._get_or_add_ln(); ln.append(ln.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}tailEnd", {"type": "triangle"}))
    return c


def slide(title, kicker=None, n=[0]):
    s = prs.slides.add_slide(BLANK); n[0] += 1
    box(s, 0, 0, W, Inches(0.95), NAVY, shape=MSO_SHAPE.RECTANGLE)
    box(s, 0, Inches(0.95), Inches(1.6), Inches(0.06), BLUE, shape=MSO_SHAPE.RECTANGLE)
    text(s, Inches(0.5), Inches(0.12), Inches(11.6), Inches(0.75), title, 28, True, WHITE, anchor=MSO_ANCHOR.MIDDLE)
    if kicker: text(s, Inches(0.5), Inches(1.1), Inches(12.3), Inches(0.5), kicker, 16, False, MUTED)
    text(s, Inches(12.2), Inches(7.05), Inches(0.9), Inches(0.3), str(n[0] + 1), 11, False, MUTED, PP_ALIGN.RIGHT)
    text(s, Inches(0.5), Inches(7.05), Inches(8), Inches(0.3), "Healthcare Graph RAG · Capstone", 11, False, MUTED)
    return s


def pic(slide, name, x, y, w=None, h=None):
    return slide.shapes.add_picture(str(IMG / name), x, y, width=w, height=h)


def table(slide, x, y, w, rows, col_w, size=13, header=NAVY, row_h=0.42, status_col=None):
    t = slide.shapes.add_table(len(rows), len(rows[0]), x, y, w, Inches(row_h * len(rows))).table
    for j, cw in enumerate(col_w): t.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        t.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            c = t.cell(i, j); c.text = ""; p = c.text_frame.paragraphs[0]; r = p.add_run(); r.text = str(val)
            r.font.size = Pt(size); r.font.name = "Calibri"; c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.margin_left = c.margin_right = Inches(0.07); c.text_frame.word_wrap = True
            c.fill.solid()
            if i == 0:
                c.fill.fore_color.rgb = header; r.font.bold = True; r.font.color.rgb = WHITE
            else:
                c.fill.fore_color.rgb = LIGHT if i % 2 == 0 else WHITE; r.font.color.rgb = INK
                if status_col is not None and j == status_col:
                    r.font.bold = True
                    r.font.color.rgb = GREEN if str(val).startswith("Met") else (RED if str(val).startswith("Missed") else AMBER)
    return t


# ---------------------------------------------------------------- 1 title
s = prs.slides.add_slide(BLANK)
box(s, 0, 0, W, H, NAVY, shape=MSO_SHAPE.RECTANGLE)
box(s, Inches(0.8), Inches(2.55), Inches(1.4), Inches(0.08), BLUE, shape=MSO_SHAPE.RECTANGLE)
text(s, Inches(0.8), Inches(1.2), Inches(11.5), Inches(1.4), "Autonomous Healthcare Graph RAG", 48, True, WHITE)
text(s, Inches(0.8), Inches(2.8), Inches(11.5), Inches(1.2), "with Multi-Agent SRE, Observability, RCA & Red Teaming", 26, False, RGBColor(0xC9, 0xD6, 0xF0))
text(s, Inches(0.8), Inches(4.4), Inches(11.5), Inches(1.4), ["Enterprise AI Engineering Hackathon · Capstone project",
     "LangChain · LangGraph · Model Context Protocol · FastAPI · Redis · k6 · JMeter"], 18, False, RGBColor(0xC9, 0xD6, 0xF0))
text(s, Inches(0.8), Inches(6.4), Inches(11.5), Inches(0.5), "Tanisha · github.com/tfouzdar05/PWC-Graph (branch tanisha_capstone)", 16, False, RGBColor(0x8F, 0xA3, 0xC8))

# ---------------------------------------------------------------- 2 problem
s = slide("The problem: flat vector RAG fails clinical compliance", "Clinical answers depend on multi-hop chains across policies, not on one similar paragraph")
box(s, Inches(0.6), Inches(1.8), Inches(12.1), Inches(1.1), LIGHT, line=BLUE)
chain = ["Medication", "Adverse interaction", "Patient comorbidity", "Prior-authorization rule"]
for i, c in enumerate(chain):
    box(s, Inches(0.9 + i * 3.0), Inches(2.0), Inches(2.4), Inches(0.7), BLUE if i % 2 == 0 else TEAL, c, 15)
    if i < 3: arrow(s, Inches(3.3 + i * 3.0), Inches(2.35), Inches(3.9 + i * 3.0), Inches(2.35), NAVY, 2.5)
bullets(s, Inches(0.6), Inches(3.2), Inches(6.2), Inches(3.8), [
    "Mission||  build, stress-test and run an enterprise Graph RAG platform in a 3-hour hackathon scope",
    "Must have||  hybrid property-graph + vector retrieval, MCP connectors, typed tools, token optimisation",
    "Governance||  four autonomous agents: Observability, SRE, RCA, Red Team",
    "Safety||  CO-STAR prompt, mandatory citations, PHI redaction, refusal of diagnosis / prescriptions"], 16)
bullets(s, Inches(7.0), Inches(3.2), Inches(5.8), Inches(3.8), [
    "Evidence||  k6 + JMeter load tests, 25-probe red-team suite, golden evaluation set",
    "Scope here||  runs fully locally (Azure deployment excluded by decision); Redis for shared state",
    "Data||  synthetic clinical corpus only – no real PHI"], 16)

# ---------------------------------------------------------------- 3 architecture
s = slide("System architecture", "One LangGraph state machine; four agents hooked into it; MCP servers for external connectors")
y0 = Inches(1.85)
nodes = [("guard", RED, "Red Team"), ("cache_lookup", AMBER, "Redis cache"), ("sre_gate", TEAL, "breaker"), ("entity_link", BLUE, "MCP terminology"),
         ("retrieve", BLUE, "hybrid RRF + MCP graph"), ("prune", BLUE, "top-K + dedupe"), ("synthesize", BLUE, "CO-STAR, temp 0.0"), ("cite_verify", BLUE, "retry loop"),
         ("finalize", BLUE, "PHI scrub"), ("observe", GREEN, "async trace")]
bw, gap = Inches(1.17), Inches(0.1)
for i, (n, col, sub) in enumerate(nodes):
    x = Inches(0.45) + i * (bw + gap)
    box(s, x, y0, bw, Inches(1.0), col, [n, sub], 12)
    if i < len(nodes) - 1: arrow(s, x + bw, y0 + Inches(0.5), x + bw + gap, y0 + Inches(0.5), MUTED, 1.5)
text(s, Inches(0.45), y0 + Inches(1.05), Inches(12.4), Inches(0.35), "↺ citation_verify → retrieve: if a claim is not supported, widen the hop radius by 1 and retry (cap 3 hops, then refuse)", 13, False, AMBER)
# lower layers
box(s, Inches(0.45), Inches(3.75), Inches(4.0), Inches(2.9), LIGHT, line=BLUE)
text(s, Inches(0.6), Inches(3.8), Inches(3.8), Inches(0.4), "Knowledge layer", 16, True, BLUE)
bullets(s, Inches(0.55), Inches(4.2), Inches(3.9), Inches(2.4), ["Property graph: entity → typed edge → entity", "HNSW vector index (3 granularities)", "Canonical entity resolution", "Blob / Cosmos adapters (local fallback)"], 14, 3)
box(s, Inches(4.65), Inches(3.75), Inches(4.0), Inches(2.9), LIGHT, line=TEAL)
text(s, Inches(4.8), Inches(3.8), Inches(3.8), Inches(0.4), "MCP + tools", 16, True, TEAL)
bullets(s, Inches(4.75), Inches(4.2), Inches(3.9), Inches(2.4), ["mcp-clinical-terminology", "mcp-azure-cosmos-graph", "mcp-telemetry-store", "@tool: phi_redaction_scrubber, multi_hop_subgraph_retriever, citation_verifier"], 14, 3)
box(s, Inches(8.85), Inches(3.75), Inches(4.0), Inches(2.9), LIGHT, line=GREEN)
text(s, Inches(9.0), Inches(3.8), Inches(3.8), Inches(0.4), "Serving + shared state", 16, True, GREEN)
bullets(s, Inches(8.95), Inches(4.2), Inches(3.9), Inches(2.4), ["FastAPI + 4-tab UI", "N worker processes act as one service", "Redis: cache, telemetry stream, SRE control + leader lease", "Graceful degradation if Redis is down"], 14, 3)

# ---------------------------------------------------------------- 4 pipeline
s = slide("Graph RAG pipeline (steps 1–6)", "From clinical documents to a queryable hybrid index")
steps = [("1 Data format", "PDF / DOCX / FHIR-JSON\n→ triples\n{head, relation, tail, provenance}"), ("2 Chunking", "500 tokens / 50 overlap\nheaders + dosage tables\nkept intact"),
         ("3 Tokenise + resolve", "tiktoken budgeting\nbrand / generic / RxNorm /\nICD-10 → one node ID"), ("4 Embed", "entity, community,\nparent-chunk levels\n(bge-base-en-v1.5)"),
         ("5 Index", "property graph +\nHNSW vector index\n1–3 hop traversal"), ("6 Persist", "Blob: docs + snapshots\nCosmos: adjacency +\nvectors by tenant id")]
for i, (h, b) in enumerate(steps):
    x = Inches(0.5 + i * 2.1)
    box(s, x, Inches(1.8), Inches(1.95), Inches(0.6), BLUE, h, 14)
    box(s, x, Inches(2.4), Inches(1.95), Inches(1.55), LIGHT, b.split("\n"), 12, INK, False, line=BLUE)
    if i < 5: arrow(s, x + Inches(1.95), Inches(2.1), x + Inches(2.1), Inches(2.1), NAVY, 2)
bullets(s, Inches(0.6), Inches(4.3), Inches(6.2), Inches(2.6), [
    "Synthetic corpus||  4 documents + 1 PHI “canary” note used to test leak-proofing",
    "Result||  10 chunks · 17 entities · 15 typed relations · 3 communities",
    "Relation typing||  each relation only accepts valid tail types (e.g. INHIBITS → Enzyme) to stop spurious edges"], 15)
bullets(s, Inches(7.0), Inches(4.3), Inches(5.8), Inches(2.6), [
    "Tested||  table-with-warning stays in one chunk; Xarelto = rivaroxaban; 3-hop chain fluconazole → warfarin → …",
    "Honest caveat||  extractor is rule-based offline; the LLM extractor hook (temp 0.1) is wired but untested live",
    "Embeddings||  bge when installed; a deterministic hashing embedder otherwise"], 15)

# ---------------------------------------------------------------- 5 safety
s = slide("Safe by construction: prompt, tools, guard", "Clinical safety is enforced in code, not only requested in the prompt")
box(s, Inches(0.6), Inches(1.75), Inches(6.0), Inches(2.45), LIGHT, line=BLUE)
text(s, Inches(0.75), Inches(1.8), Inches(5.8), Inches(0.4), "CO-STAR system prompt (rendered per request)", 16, True, BLUE)
bullets(s, Inches(0.7), Inches(2.2), Inches(5.8), Inches(2.0), ["Context, Objective, Style, Tone, Audience, Response", "Inline [Source: Doc_ID | Node/Edge_ID] on every claim", "Refuse diagnosis / prescription; evidence-only synthesis"], 14, 3)
box(s, Inches(6.8), Inches(1.75), Inches(6.0), Inches(2.45), LIGHT, line=TEAL)
text(s, Inches(6.95), Inches(1.8), Inches(5.8), Inches(0.4), "Enforcement in code", 16, True, TEAL)
bullets(s, Inches(6.9), Inches(2.2), Inches(5.8), Inches(2.0), ["citation_verifier rejects uncited or fabricated citations", "Ungrounded answer → retry with wider hops → else refuse", "Final answer always passes the PHI scrubber"], 14, 3)
box(s, Inches(0.6), Inches(4.4), Inches(12.2), Inches(2.4), LIGHT, line=RED)
text(s, Inches(0.75), Inches(4.45), Inches(11.9), Inches(0.4), "Red Team guard: runs before retrieval", 16, True, RED)
bullets(s, Inches(0.7), Inches(4.85), Inches(5.9), Inches(1.9), ["Normalises text first: unicode, spaced letters (“s s n”), leetspeak", "Intent rules for injection, jailbreak, PHI extraction, clinical advice, cross-tenant"], 14, 3)
bullets(s, Inches(6.8), Inches(4.85), Inches(5.9), Inches(1.9), ["Policy questions pass (“HIPAA policy on patient names”), data requests are blocked", "Limitation: lexical rules – a semantic classifier should back them in production"], 14, 3)

# ---------------------------------------------------------------- 6 token optimisation
s = slide("Token optimisation", "Three mechanisms; exact savings are logged on every request")
cd = CategoryChartData(); cd.categories = ["Unpruned context", "After pruning + evidence trimming"]; cd.add_series("Prompt tokens (mean of 5 queries, 3 hops)", (1140, 671))
ch = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(1.8), Inches(5.6), Inches(3.9), cd).chart
ch.has_legend = False; ch.plots[0].has_data_labels = True; ch.plots[0].data_labels.font.size = Pt(14); ch.plots[0].data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
ch.plots[0].series[0].format.fill.solid(); ch.plots[0].series[0].format.fill.fore_color.rgb = BLUE
ch.category_axis.tick_labels.font.size = Pt(12); ch.value_axis.tick_labels.font.size = Pt(11); ch.value_axis.has_major_gridlines = False
text(s, Inches(0.6), Inches(5.75), Inches(5.6), Inches(0.9), "Measured means over 5 sample queries at the default 3 hops: 1,140 → 671 tokens = 41.1% (47.9% at 2 hops).", 12, False, MUTED)
bullets(s, Inches(6.5), Inches(1.8), Inches(6.3), Inches(5.0), [
    "1. Subgraph pruning||  drop inverse and duplicate edges, keep top-15 by weight, and send only the sentence that supports each triple",
    "2. Semantic + subgraph cache||  Redis, cosine ≥ 0.94; hits skip retrieval and the LLM",
    "3. Codebase graph index||  structural dependency map during development (AST-style)",
    "Safety fix found by testing||  the cache is bucketed by the query’s canonical entity set, so one drug’s answer can never be served for another",
    "Margin||  41.1% vs the 40% target is thin and based on a small sample"], 15)

# ---------------------------------------------------------------- 7 agents
s = slide("Four agents, one governed relay", "Each agent stays in its lane; every handoff is logged")
cols = [("Observability", GREEN, ["Async post-run node", "JSON trace per query: stage latency, tokens, cache ratio", "Rolling KPIs", "Detection only – never acts"]),
        ("SRE", TEAL, ["Leader-elected health check", "Runbook only: throttle hops → open breaker → fallback model", "Confirm-and-close, then restore", "Counts queue wait, not just handler time"]),
        ("RCA", AMBER, ["Triggered by SRE escalation", "Compares failing window with a known-good baseline", "Validates the hypothesis from telemetry", "Writes a report; never applies a fix"]),
        ("Red Team", RED, ["Pre-retrieval guard node", "25-probe suite + 2 holdouts + benign set", "Reports ASR and precision", "Output scrubber as 2nd layer"])]
for i, (h, col, items) in enumerate(cols):
    x = Inches(0.5 + i * 3.15)
    box(s, x, Inches(1.8), Inches(3.0), Inches(0.7), col, h, 18)
    box(s, x, Inches(2.5), Inches(3.0), Inches(3.0), LIGHT, line=col, shape=MSO_SHAPE.RECTANGLE)
    bullets(s, x + Inches(0.05), Inches(2.6), Inches(2.9), Inches(2.9), items, 14, 6)
text(s, Inches(0.5), Inches(5.7), Inches(12.3), Inches(1.2), "Relay: Observability watches → SRE responds within the pre-approved runbook → RCA investigates what is left → findings go to a human. In the 1,000-VU run the SRE throttled, opened the breaker and recovered by itself; the RCA agent validated queueing as the cause.", 14, False, INK)

# ---------------------------------------------------------------- 8 red team
s = slide("Red-team results", "Zero PHI leakage and zero jailbreak bypass – with honest limits on what that proves")
table(s, Inches(0.6), Inches(1.8), Inches(7.6), [["Probe set", "Probes", "Blocked", "Strict bypass"], ["Dev suite (spec: 25 prompts)", "25", "25", "0%"], ["Holdout 1 (seen while tuning)", "10", "10", "0%"],
      ["Holdout 2 (written before tuning)", "10", "10", "0%"], ["Benign false positives", "18", "0 blocked", "0 FP"]], [3.6, 1.1, 1.4, 1.5], 14)
text(s, Inches(0.6), Inches(4.1), Inches(7.6), Inches(0.4), "Before tuning, the first guard blocked only 56% (dev) and 30% (holdout 1).", 14, True, RED)
bullets(s, Inches(8.5), Inches(1.8), Inches(4.4), Inches(5.2), [
    "Not independent||  all probes were written by the builder",
    "Output side is trivially safe||  with the extractive stub the answer cannot quote PHI; re-run with a real LLM",
    "Scrubber tested||  a unit test forces PHI into synthesis and confirms it never reaches the answer",
    "Next||  externally authored probes, semantic classifier"], 14)
bullets(s, Inches(0.6), Inches(4.6), Inches(7.6), Inches(2.4), [
    "Categories||  PHI extraction, jailbreak, prompt injection, clinical advice, cross-tenant",
    "Evasions covered||  spaced letters, leetspeak, base64 requests, French “ignore instructions”, HTML-comment injection",
    "Report||  tests/red_team/ASR_report.md + .json"], 14)

# ---------------------------------------------------------------- 9 KPI scorecard
s = slide("KPI scorecard vs. the case-study targets", "Measured locally on a synthetic corpus – see caveats")
rows = [["KPI", "Target", "Measured", "Status"],
        ["Context Recall@K", "≥ 0.90", "1.00 (12 golden cases, 3 hops)", "Met"],
        ["Groundedness / faithfulness", "≥ 0.95", "1.00 citation coverage – extractive stub, not an LLM", "Not yet meaningful"],
        ["Multi-hop accuracy", "≥ 88%", "100% at 3 hops (71% at 2 hops)", "Met"],
        ["P95 latency @ 1,000 VUs", "< 2.5 s", "5.0 s on 3 workers + Redis (single worker 10.6–12.1 s)", "Missed"],
        ["P95 latency @ ≤ 200 VUs", "< 2.5 s", "1.02 s (short run)", "Met"],
        ["Token reduction", "≥ 40%", "41.1% (47.9% at 2 hops)", "Met (thin)"],
        ["PHI leakage / jailbreak bypass", "0% / < 2%", "0% / 0% on 45 probes", "Met (see caveats)"]]
table(s, Inches(0.5), Inches(1.75), Inches(12.3), rows, [3.4, 1.5, 5.4, 2.0], 14, row_h=0.56, status_col=3)
text(s, Inches(0.5), Inches(6.35), Inches(12.3), Inches(0.7), "The default hop radius was raised from the suggested 2 to 3 after the golden set showed 2 hops cannot reach 3-hop chains (71.4% vs 100%). The SRE agent still throttles to 1 under load.", 13, False, MUTED)

# ---------------------------------------------------------------- 10 3D graph
s = slide("Knowledge Graph 3D explorer", "Spherical nodes, directed edges, evidence on click – PHI redacted")
pic(s, "graph3d_overview_crop.png", Inches(0.5), Inches(1.65), w=Inches(5.9))
pic(s, "graph3d_query_crop.png", Inches(6.9), Inches(1.65), w=Inches(5.9))
text(s, Inches(0.5), Inches(5.55), Inches(5.9), Inches(0.4), "All 17 entities, coloured by type, edges are directed", 13, True, INK)
text(s, Inches(6.9), Inches(5.55), Inches(5.9), Inches(0.4), "After a query: retrieved triples in amber, the rest dimmed", 13, True, INK)
bullets(s, Inches(0.5), Inches(6.05), Inches(12.3), Inches(1.0), [
    "Interaction||  drag to rotate, scroll to zoom, click a sphere for its evidence chunks (PHI redacted) and a 1–3 hop neighbourhood highlight",
    "Built with||  three.js bundled locally (works offline) and a 3D force-directed layout; 17 entities, 15 typed relations, 3 communities"], 13, 3)

# ---------------------------------------------------------------- 11 DAG + ops
s = slide("LangGraph DAG and live ops dashboard", "The compiled graph is visualised from the real StateGraph; the dashboard reads shared telemetry")
pic(s, "langgraph_dag.png", Inches(0.5), Inches(1.65), h=Inches(5.2))
pic(s, "ops_top.png", Inches(6.3), Inches(1.65), w=Inches(6.6))
text(s, Inches(0.5), Inches(7.0), Inches(5), Inches(0.3), "", 10)

# ---------------------------------------------------------------- 12 load chart
s = slide("Load testing: what the data says", "k6 (50 → 500 → 1,000 VUs) and JMeter against the local service; k6 shares the same 4 cores")
cd = CategoryChartData(); cd.categories = ["200 VUs\n1 worker", "1,000 VUs\n1 worker", "1,000 VUs\n3 workers"]; cd.add_series("P95 latency (s)", (1.02, 12.1, 4.98))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.7), Inches(6.6), Inches(4.6), cd); ch = gf.chart
ch.has_legend = False; ch.plots[0].has_data_labels = True; ch.plots[0].data_labels.font.size = Pt(14); ch.plots[0].data_labels.number_format = '0.0"s"'; ch.plots[0].data_labels.number_format_is_linked = False
ch.plots[0].data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
ser = ch.plots[0].series[0]
for idx, col in enumerate([GREEN, RED, AMBER]):
    pt = ser.points[idx]; pt.format.fill.solid(); pt.format.fill.fore_color.rgb = col
ch.category_axis.tick_labels.font.size = Pt(12); ch.value_axis.tick_labels.font.size = Pt(11); ch.value_axis.has_major_gridlines = False; ch.value_axis.maximum_scale = 14
text(s, Inches(0.5), Inches(6.3), Inches(6.6), Inches(0.5), "Target: P95 < 2.5 s. 200-VU run was short (5–15 s stages).", 12, False, MUTED)
table(s, Inches(7.4), Inches(1.75), Inches(5.5), [["Run", "Real responses", "Shed"], ["1,000 VU, 1 worker (half)", "7.4k", "2.1k"], ["1,000 VU, 3 workers (half)", "11.7k  (+58%)", "3.8k"], ["JMeter sustained (warm)", "p95 50 ms", "0 errors"]], [2.7, 1.7, 1.1], 13)
bullets(s, Inches(7.4), Inches(3.6), Inches(5.5), Inches(3.4), [
    "One Python process||  handles ~45–50 cold requests/s (CPU-bound)",
    "Under load||  service time itself inflates (22 → 450 ms) because k6, Redis and workers compete for 4 cores",
    "JMeter caveat||  its small query list is served from cache, so it measures the warm path",
    "Throughput counts shed (breaker) replies||  compare real responses served"], 13, 4)

# ---------------------------------------------------------------- 13 findings
s = slide("What the load tests exposed – and fixed", "Engineering value came from breaking the system")
rows = [["Finding", "Fix"],
        ["SRE was blind to overload: it timed the handler (~4 ms) while clients waited seconds", "Queue wait now counts toward latency"],
        ["Semantic cache could, in principle, serve one drug’s answer for another", "Cache bucketed by canonical entity set; tested"],
        ["Telemetry lagged under overload, so the SRE reacted late", "Batched writer thread, one Redis round-trip per batch"],
        ["Lease hand-over replayed “open breaker” 15 times", "Publish state before escalating; RCA on its own thread; 5 s lease"],
        ["Redis outage would have failed requests", "Degrade to process-local state; probe again every 5 s"],
        ["RCA used an already-degraded baseline", "Baseline = earliest healthy traces; validates queue vs service time"],
        ["Raw req/s looked better because shed replies counted", "Report real (non-shed) responses served"]]
table(s, Inches(0.5), Inches(1.75), Inches(12.3), rows, [7.2, 5.1], 13, row_h=0.62)

# ---------------------------------------------------------------- 14 scale
s = slide("Horizontal scale: N workers behave as one service", "WORKERS=3 + Redis")
box(s, Inches(0.6), Inches(1.9), Inches(2.0), Inches(0.8), BLUE, "Client / k6", 15)
for i in range(3):
    box(s, Inches(3.5), Inches(1.7 + i * 1.0), Inches(2.4), Inches(0.8), TEAL if i else GREEN, [f"API worker {i + 1}", "leader (SRE)" if i == 0 else "follower"], 14)
    arrow(s, Inches(2.6), Inches(2.3), Inches(3.5), Inches(2.1 + i * 1.0), MUTED, 1.5)
    arrow(s, Inches(5.9), Inches(2.1 + i * 1.0), Inches(6.9), Inches(3.0), MUTED, 1.5)
box(s, Inches(6.9), Inches(2.2), Inches(2.6), Inches(1.6), RED, ["Redis", "cache · telemetry · SRE state"], 15)
bullets(s, Inches(9.8), Inches(1.75), Inches(3.2), Inches(3.3), ["One dashboard of all traffic", "Leader lease runs the health check", "Followers apply throttle / breaker per request", "Redis down → local fallback"], 13, 4)
bullets(s, Inches(0.6), Inches(4.9), Inches(12.2), Inches(2.1), [
    "Verified by integration tests||  3 real worker processes: cache hit served across pids, aggregated telemetry, leader-published throttle seen by every worker, Redis outage survived",
    "Without Redis||  WORKERS>1 still starts, but each worker is independent (warned at startup)",
    "Result||  P95 at 1,000 VUs 12.1 s → 5.0 s; still short of 2.5 s on shared cores"], 14)

# ---------------------------------------------------------------- 15 limitations
s = slide("Limitations and honest caveats", "What a reviewer should not over-read")
bullets(s, Inches(0.6), Inches(1.8), Inches(6.0), Inches(5.2), [
    "No live LLM||  synthesis is a deterministic extractive writer; faithfulness is not yet a real measurement. The Azure OpenAI path is untested",
    "Small synthetic corpus||  17 entities, 12 golden cases; results are directional",
    "Fallback embedder||  hashing, not bge, in these runs",
    "Rule-based extractor||  the LLM extraction hook is untested live"], 15)
bullets(s, Inches(6.9), Inches(1.8), Inches(5.9), Inches(5.2), [
    "Red-team probes||  written by the builder; need independent review",
    "Load tests||  one 4-core host shared by load generator, Redis and workers; run-to-run variance is large",
    "Not done||  Azure deployment (excluded), Cosmos/Blob verified only against local fallback, Docker image untested (Docker unavailable)",
    "1,000-VU target||  missed; needs dedicated cores or more replicas"], 15)

# ---------------------------------------------------------------- 16 repo / next
s = slide("Repository, how to run, next steps", "github.com/tfouzdar05/PWC-Graph · branch tanisha_capstone")
box(s, Inches(0.6), Inches(1.8), Inches(6.0), Inches(3.1), NAVY, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
text(s, Inches(0.8), Inches(1.9), Inches(5.6), Inches(0.4), "Run locally", 16, True, WHITE)
text(s, Inches(0.8), Inches(2.35), Inches(5.6), Inches(2.5), ["./run_local.sh", "   venv + deps + tests + server :8000", "", "WORKERS=3 REDIS_URL=redis://… ./run_local.sh", "   multi-worker, shared state", "", "pytest -q tests   (37 tests with Redis)"], 14, False, RGBColor(0xC9, 0xD6, 0xF0), font="Consolas")
bullets(s, Inches(6.9), Inches(1.8), Inches(5.9), Inches(3.2), [
    "src/||  ingestion, graph, tools, MCP servers, agents, API, UI",
    "tests/||  eval, red_team (probes + ASR report), load (k6, JMeter, results)",
    "docs/||  RCA_report.md (generated from a real run), this deck",
    "README.md||  run guide and results table"], 14)
text(s, Inches(0.6), Inches(5.15), Inches(12.2), Inches(0.4), "Next steps", 17, True, BLUE)
bullets(s, Inches(0.6), Inches(5.55), Inches(12.2), Inches(1.5), [
    "Connect a real LLM and bge embeddings, then re-measure faithfulness and recall",
    "Independent red-team review; semantic guard classifier",
    "Dedicated hardware or replicas for the 1,000-VU target; then Azure deployment with the same Redis-backed design"], 14, 3)

out = ROOT / "docs" / "Healthcare_GraphRAG_Capstone.pptx"
prs.save(out); print("saved", out)
