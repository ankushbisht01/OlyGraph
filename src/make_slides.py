#!/usr/bin/env python3
"""Generate the OlyGraph presentation: result charts + architecture diagrams (matplotlib) assembled
into a PowerPoint (python-pptx).

    ./.venv/bin/python src/make_slides.py
Outputs: paper/figures/*.png and paper/OlyGraph.pptx
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "paper" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

# palette
NAVY, GOLD, INK = "#1f3a5f", "#e8a33d", "#222222"
GREEN, BLUE, ORANGE, GREY = "#2e8b57", "#2f6fb0", "#e07b39", "#9aa0a6"
MUTED = "#c4cdd6"
plt.rcParams.update({"font.size": 13, "font.family": "DejaVu Sans",
                     "axes.spines.top": False, "axes.spines.right": False,
                     "figure.dpi": 160, "savefig.dpi": 160})


# ----------------------------------------------------------------------------- diagram helpers
def _box(ax, x, y, w, h, text, fc, tc="white", fs=12, bold=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fc, ec="none"))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=tc, fontsize=fs,
            fontweight="bold" if bold else "normal", linespacing=1.25)


def _arrow(ax, p1, p2, color="#5a6675", lw=2.2, style="-|>"):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=18, color=color,
                                 lw=lw, shrinkA=2, shrinkB=2))


def _canvas(w=13.3, h=6.0):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 16); ax.set_ylim(0, 9); ax.axis("off")
    return fig, ax


# ----------------------------------------------------------------------------- architecture
def fig_architecture():
    fig, ax = _canvas()
    ax.text(8, 8.55, "OlyGraph — System Architecture", ha="center", fontsize=17,
            fontweight="bold", color=INK)
    y, h, w = 5.0, 1.3, 2.55
    xs = [0.25, 3.15, 6.05, 8.95, 11.85]
    labels = [("Olympedia\ndata (CSV)", GREY), ("ETL\n(rdflib)", NAVY),
              ("OlyGraph KG\n3.36M triples", NAVY), ("Apache Jena\nFuseki (SPARQL)", NAVY),
              ("KG-RAG\n4 methods", GREEN)]
    for x, (lab, c) in zip(xs, labels):
        _box(ax, x, y, w, h, lab, c)
    for i in range(len(xs) - 1):
        _arrow(ax, (xs[i] + w, y + h / 2), (xs[i + 1], y + h / 2))
    # ontology governs ETL + KG (centered below)
    _box(ax, 3.5, 2.5, 3.4, 1.05, "OlyGraph Ontology\n(OWL + SHACL)", GOLD, INK, 12)
    _arrow(ax, (4.6, 3.55), (4.4, y), color=GOLD)
    _arrow(ax, (6.4, 3.55), (7.0, y), color=GOLD)
    # Wikidata linking (to the right of ontology, short arrow up to KG)
    _box(ax, 7.5, 2.5, 2.7, 1.05, "Wikidata\nowl:sameAs", "#7a5ea8", fs=11)
    _arrow(ax, (8.5, 3.55), (8.0, y), color="#7a5ea8")
    # eval
    _box(ax, 11.85, 2.6, 2.7, 1.2, "Evaluation\n200-q benchmark", "#5a6675", fs=11)
    _arrow(ax, (13.1, y), (13.2, 3.8))
    # deployment
    _box(ax, 8.7, 7.0, 5.7, 0.95, "Live: Vercel (ontology) + HF Space (SPARQL)", GREEN, fs=11)
    _arrow(ax, (10.4, 7.0), (10.2, y + h), color=GREEN)
    fig.tight_layout(); fig.savefig(FIG / "architecture.png", bbox_inches="tight"); plt.close(fig)


def fig_ontology_model():
    fig, ax = _canvas()
    ax.text(8, 8.55, "Core Ontology Design — the n-ary Participation node", ha="center",
            fontsize=17, fontweight="bold", color=INK)
    bx, by, bw, bh = 6.4, 4.0, 3.2, 1.25
    _box(ax, bx, by, bw, bh, "Participation", GOLD, INK, 14)
    # (spoke box xy, target point on the spoke facing centre, start point on the Participation edge)
    spokes = [("Athlete", 2.0, 6.6, NAVY, (4.7, 7.1), (bx + 0.3, by + bh)),
              ("Event", 11.7, 6.6, NAVY, (11.7, 7.1), (bx + bw - 0.3, by + bh)),
              ("Olympic Games", 11.7, 4.1, NAVY, (11.7, 4.6), (bx + bw, by + bh / 2)),
              ("NOC", 11.7, 1.7, NAVY, (11.7, 2.2), (bx + bw - 0.3, by)),
              ("Medal\n(Gold/Silver/Bronze)", 2.0, 1.7, "#b5462f", (4.7, 2.2), (bx + 0.3, by))]
    for lab, x, y, c, tgt, start in spokes:
        _box(ax, x, y, 2.7, 1.0, lab, c, fs=12)
        _arrow(ax, start, tgt, color="#5a6675")
    ax.text(8, 0.7, "One Participation ties an athlete to an event at a specific Games, the NOC "
                    "represented, and any medal — so every medal is correctly attributed.",
            ha="center", fontsize=11.5, color="#444", style="italic")
    fig.tight_layout(); fig.savefig(FIG / "ontology_model.png", bbox_inches="tight"); plt.close(fig)


def fig_rag_methods():
    fig, ax = _canvas(13.3, 6.2)
    ax.text(8, 8.6, "Four Question-Answering Methods", ha="center", fontsize=17,
            fontweight="bold", color=INK)
    rows = [("llm_only", GREY, ["LLM (closed-book)"]),
            ("vector_rag", BLUE, ["embed (HF MiniLM)", "retrieve facts", "LLM"]),
            ("text2sparql", GREEN, ["LLM writes SPARQL", "Fuseki executes", "LLM"]),
            ("subgraph", ORANGE, ["entity link", "k-hop subgraph", "LLM"])]
    ys = [7.0, 5.2, 3.4, 1.6]
    for (name, c, steps), y in zip(rows, ys):
        _box(ax, 0.25, y, 2.4, 1.2, name, c, fs=12)
        x = 3.2
        for s in steps:
            _box(ax, x, y, 2.5, 1.2, s, NAVY if "Fuseki" not in s else "#3d7d6e", fs=10.5)
            _arrow(ax, (x - 0.5, y + 0.6), (x, y + 0.6))
            x += 3.0
        _box(ax, x, y, 1.9, 1.2, "Answer", "#444", fs=11)
        _arrow(ax, (x - 0.5, y + 0.6), (x, y + 0.6))
    ax.text(8, 0.55, "KG-grounded methods (text2sparql, subgraph) query OlyGraph; vector_rag uses "
                     "dense embeddings; llm_only has no KG.", ha="center", fontsize=11,
            color="#444", style="italic")
    fig.tight_layout(); fig.savefig(FIG / "rag_methods.png", bbox_inches="tight"); plt.close(fig)


# ----------------------------------------------------------------------------- charts
def _barlabels(ax, bars, fmt="{:.0f}", dy=1):
    for b in bars:
        v = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, v + dy, fmt.format(v), ha="center",
                va="bottom", fontsize=10.5, fontweight="bold", color="#333")


def fig_rag_results():
    cats = ["Factual\n(obscure athletes)", "Aggregation\n(medal counts)"]
    data = {"text2sparql": ([100, 66], GREEN), "vector_rag": ([86, 0], BLUE),
            "subgraph": ([76, 12], ORANGE), "llm_only": ([0, 0], GREY)}
    fig, ax = plt.subplots(figsize=(11, 5.6))
    import numpy as np
    x = np.arange(len(cats)); wbar = 0.2
    for i, (name, (vals, c)) in enumerate(data.items()):
        bars = ax.bar(x + (i - 1.5) * wbar, vals, wbar, label=name, color=c)
        _barlabels(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(cats, fontsize=12)
    ax.set_ylabel("Answer accuracy (%)"); ax.set_ylim(0, 110)
    ax.set_title("KG grounding vs the bare LLM  —  Groq llama-3.1-8b, 100 questions",
                 fontweight="bold")
    ax.legend(ncol=4, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    ax.annotate("only structured SPARQL\ncan count", xy=(1.0, 66), xytext=(1.25, 92),
                fontsize=10.5, color=GREEN, ha="center",
                arrowprops=dict(arrowstyle="-|>", color=GREEN))
    fig.tight_layout(); fig.savefig(FIG / "rag_results.png", bbox_inches="tight"); plt.close(fig)


def fig_ontology_metrics():
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    onts = ["OlyGraph", "FOAF", "BBC Sport", "DBpedia", "schema.org"]
    rr = [0.719, 0.778, 0.687, 0.590, 0.467]
    colors = [NAVY, MUTED, MUTED, MUTED, MUTED]
    b1 = axes[0].bar(onts, rr, color=colors)
    axes[0].set_title("Relationship Richness (OntoQA)", fontweight="bold")
    axes[0].set_ylim(0, 0.9)
    for b in b1:
        axes[0].text(b.get_x() + b.get_width() / 2, b.get_height() + 0.01,
                     f"{b.get_height():.2f}", ha="center", fontsize=10, fontweight="bold")
    axes[0].tick_params(axis="x", rotation=30)
    disj = [100, 27, 0, 4, 0]
    b2 = axes[1].bar(onts, disj, color=colors)
    axes[1].set_title("Class disjointness coverage (%)", fontweight="bold")
    axes[1].set_ylim(0, 115)
    for b in b2:
        axes[1].text(b.get_x() + b.get_width() / 2, b.get_height() + 2,
                     f"{int(b.get_height())}%", ha="center", fontsize=10, fontweight="bold")
    axes[1].tick_params(axis="x", rotation=30)
    fig.suptitle("OlyGraph ontology vs reference vocabularies", fontsize=14, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "ontology_metrics.png", bbox_inches="tight"); plt.close(fig)


def fig_kg_compare():
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.4))
    pairs = [("Triples (millions)", [3.36, 1.78], "{:.2f}"),
             ("Entities typed (%)", [100, 34], "{:.0f}%"),
             ("Wikidata owl:sameAs", [376, 0], "{:.0f}")]
    names = ["OlyGraph", "wallscope"]
    for ax, (title, vals, fmt) in zip(axes, pairs):
        bars = ax.bar(names, vals, color=[NAVY, MUTED])
        ax.set_title(title, fontweight="bold", fontsize=12)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height(), fmt.format(v),
                    ha="center", va="bottom", fontsize=11, fontweight="bold")
        ax.set_ylim(0, max(vals) * 1.25 + 0.5)
        ax.tick_params(axis="x", labelsize=11)
    fig.suptitle("OlyGraph vs a peer Olympic KG (wallscope)", fontsize=14, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "kg_compare.png", bbox_inches="tight"); plt.close(fig)


def fig_kg_scale():
    ents = [("Participations", 315123), ("Athletes", 155861), ("Teams", 22769),
            ("Events", 7397), ("NOCs", 234), ("Games editions", 64)]
    ents.reverse()
    labels = [e[0] for e in ents]; vals = [e[1] for e in ents]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    bars = ax.barh(labels, vals, color=NAVY)
    ax.set_xscale("log"); ax.set_xlim(10, 1e6)
    for b, v in zip(bars, vals):
        ax.text(b.get_width() * 1.15, b.get_y() + b.get_height() / 2, f"{v:,}",
                va="center", fontsize=11, fontweight="bold", color="#333")
    ax.set_title("OlyGraph knowledge graph — 3,357,727 triples", fontweight="bold")
    ax.set_xlabel("count (log scale)")
    fig.tight_layout(); fig.savefig(FIG / "kg_scale.png", bbox_inches="tight"); plt.close(fig)


def generate_figures():
    fig_architecture(); fig_ontology_model(); fig_rag_methods()
    fig_rag_results(); fig_ontology_metrics(); fig_kg_compare(); fig_kg_scale()
    print("figures ->", FIG.relative_to(ROOT))


# ============================================================================= deck
from pptx import Presentation               # noqa: E402
from pptx.util import Inches, Pt            # noqa: E402
from pptx.dml.color import RGBColor         # noqa: E402
from pptx.enum.text import PP_ALIGN         # noqa: E402
from pptx.enum.shapes import MSO_SHAPE      # noqa: E402

PPTX = ROOT / "paper" / "OlyGraph.pptx"
C_NAVY, C_GOLD, C_INK, C_GREY = RGBColor(0x1f, 0x3a, 0x5f), RGBColor(0xe8, 0xa3, 0x3d), \
    RGBColor(0x22, 0x22, 0x22), RGBColor(0x55, 0x60, 0x6b)
BLANK = 6


def _para(tf, text, size, color, bold=False, align=PP_ALIGN.LEFT, first=False, italic=False):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    r = p.add_run(); r.text = text
    f = r.font
    f.size, f.bold, f.italic, f.color.rgb = Pt(size), bold, italic, color
    f.name = "Calibri"
    return p


def _txt(slide, x, y, w, h):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tb.text_frame.word_wrap = True
    return tb.text_frame


def _rect(slide, x, y, w, h, color):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid(); s.fill.fore_color.rgb = color; s.line.fill.background()
    s.shadow.inherit = False
    return s


def _title(slide, text):
    _rect(slide, 0, 0, 13.333, 0.18, C_GOLD)
    tf = _txt(slide, 0.5, 0.35, 12.3, 0.9)
    _para(tf, text, 30, C_NAVY, bold=True, first=True)


def _img(prs, title, img, caption=None):
    s = prs.slides.add_slide(prs.slide_layouts[BLANK]); _title(s, title)
    s.shapes.add_picture(str(FIG / img), Inches(1.17), Inches(1.55), width=Inches(11.0))
    if caption:
        _para(_txt(s, 1.0, 6.85, 11.3, 0.55), caption, 13, C_GREY, italic=True,
              align=PP_ALIGN.CENTER, first=True)
    return s


def _bullets(prs, title, items):
    s = prs.slides.add_slide(prs.slide_layouts[BLANK]); _title(s, title)
    tf = _txt(s, 0.9, 1.7, 11.6, 5.2)
    for i, it in enumerate(items):
        sub = it.startswith("  ")
        p = _para(tf, ("–  " if sub else "•  ") + it.strip(), 17 if sub else 19,
                  C_INK if not sub else C_GREY, first=(i == 0))
        p.space_after = Pt(10)
        if sub:
            p.level = 1
    return s


def build_deck():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    # title slide
    s = prs.slides.add_slide(prs.slide_layouts[BLANK])
    _rect(s, 0, 0, 13.333, 7.5, C_NAVY)
    _rect(s, 0, 4.0, 13.333, 0.05, C_GOLD)
    _para(_txt(s, 1, 2.0, 11.3, 1.4), "OlyGraph", 60, C_GOLD, bold=True,
          align=PP_ALIGN.CENTER, first=True)
    tf = _txt(s, 1, 4.2, 11.3, 2.0)
    _para(tf, "Knowledge Graphs for LLM Knowledge Enhancement", 24,
          RGBColor(0xff, 0xff, 0xff), bold=True, align=PP_ALIGN.CENTER, first=True)
    _para(tf, "An Olympic Games case study", 18, RGBColor(0xcf, 0xda, 0xe6),
          align=PP_ALIGN.CENTER)
    _para(tf, "Ankush Bisht  ·  2026", 15, C_GOLD, align=PP_ALIGN.CENTER)

    _bullets(prs, "Motivation", [
        "LLMs are fluent but hallucinate long-tail facts, cannot do exact aggregation, and cite no source.",
        "Knowledge graphs provide structured, verifiable, queryable knowledge with provenance.",
        "Research question: does grounding an LLM in a knowledge graph improve factual QA — and which method wins?",
        "Case study: the Olympic Games — rich entities, relationships, counts and history."])

    _bullets(prs, "Key Contributions", [
        "OlyGraph ontology — an OWL model with an n-ary Participation node; reuses schema.org / FOAF; SHACL-validated.",
        "A 3.36-million-triple Linked Open Data knowledge graph built from Olympedia and linked to Wikidata.",
        "Live, free public deployment — ontology on Vercel, SPARQL endpoint on a Hugging Face Space.",
        "Four KG-RAG methods over a common, provider-agnostic interface (runs free on Groq).",
        "A 200-question KG-grounded benchmark + reproducible evaluation isolating where KG grounding helps."])

    _img(prs, "System Architecture", "architecture.png",
         "Olympedia → ETL → a 3.36M-triple KG served by Fuseki, governed by the ontology, "
         "linked to Wikidata, powering four RAG methods and the evaluation.")
    _img(prs, "The OlyGraph Ontology", "ontology_model.png",
         "12 classes reusing schema.org / FOAF; the n-ary Participation node ties "
         "athlete × event × Games × NOC × medal — so every medal is correctly attributed.")
    _img(prs, "Ontology Evaluation", "ontology_metrics.png",
         "Highest Relationship Richness among domain ontologies and 100% class disjointness; "
         "0 critical OOPS! pitfalls; 100% competency-question coverage.")
    _img(prs, "Knowledge Graph at Scale", "kg_scale.png",
         "3,357,727 triples · 155,861 athletes · 315,123 participations · 376 owl:sameAs links to "
         "Wikidata · SHACL-conformant, served from Apache Jena Fuseki.")
    _img(prs, "OlyGraph vs a Peer Olympic KG", "kg_compare.png",
         "Larger, fully typed, and the only one interlinked to the LOD cloud (376 sameAs vs 0).")
    _img(prs, "Four Question-Answering Methods", "rag_methods.png",
         "A shared interface; the LLM is provider-agnostic — these results run free on Groq.")
    _img(prs, "Results — KG grounding beats the bare LLM", "rag_results.png",
         "Groq llama-3.1-8b, 100 questions. text2sparql also writes valid SPARQL 97% of the time "
         "(executes 91%).")

    _bullets(prs, "Key Findings", [
        "Long-tail facts: the bare LLM scores 0% (it has not memorised obscure athletes); every KG method beats it.",
        "  text2sparql 100% · dense vector-RAG 86% · subgraph 76% on factual lookup.",
        "Aggregation/counting needs structured access: only text2sparql succeeds (66%).",
        "  vector-RAG 0% · subgraph 12% — retrieval can surface facts but cannot count them.",
        "The LLM writes valid, executable SPARQL 97% of the time; KG grounding adds provenance and curbs hallucination."])

    _bullets(prs, "Live & Reproducible", [
        "Ontology (HTML + Turtle / RDF-XML / JSON-LD):  olympic-data-knowledge-graph.vercel.app",
        "Public SPARQL endpoint:  ankush0106-olympic-kg-sparql.hf.space/olympics/sparql",
        "All free, no credit card — Vercel + Hugging Face Space; resumable evaluation harness.",
        "Ontology, KG, 200-question benchmark and code released (MIT / CC-BY-4.0)."])

    _bullets(prs, "Conclusion & Future Work", [
        "Knowledge-graph grounding substantially improves factual and aggregation QA over a bare LLM and vanilla vector-RAG.",
        "Structured query (text-to-SPARQL) is essential for aggregation — retrieval cannot count.",
        "Future: complete the full 200-question, multi-model evaluation; hybrid retrieval + SPARQL; new domains.",
        "OlyGraph shows a small, well-engineered KG can measurably enhance an LLM's reliability."])

    prs.save(PPTX)
    print("deck ->", PPTX.relative_to(ROOT), f"({len(prs.slides)} slides)")


if __name__ == "__main__":
    generate_figures()
    build_deck()
