"""
Generate deterministic benchmark PDF fixtures for TC07 and TC09 (W6-1).

Creates:
- backend/tests/fixtures/tc07_rag_draft.pdf
- backend/tests/fixtures/tc09_hardware_datasheet.pdf

Uses PyMuPDF (fitz.Story) so tables and typography render cleanly with a real
text layer that `app.tools.parse_pdf` extracts accurately as Markdown.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO_ROOT / "backend" / "tests" / "fixtures"

_COMMON_CSS = """
body {
    font-family: Helvetica, Arial, sans-serif;
    font-size: 9.5pt;
    line-height: 1.42;
    color: #1a1a1a;
}
h1 {
    font-size: 14pt;
    margin-bottom: 4pt;
    color: #0f2942;
}
h2 {
    font-size: 11pt;
    margin-top: 12pt;
    margin-bottom: 4pt;
    color: #0f2942;
    border-bottom: 1px solid #cbd5e1;
    padding-bottom: 2pt;
}
h3 {
    font-size: 10pt;
    margin-top: 8pt;
    margin-bottom: 3pt;
    color: #1e3a5f;
}
.meta {
    font-size: 8.5pt;
    color: #475569;
    margin-bottom: 10pt;
}
.abstract {
    background-color: #f8fafc;
    border-left: 3px solid #2563eb;
    padding: 6pt 8pt;
    margin-bottom: 10pt;
}
table {
    width: 100%;
    border-collapse: collapse;
    margin-top: 6pt;
    margin-bottom: 10pt;
    font-size: 8.5pt;
}
th, td {
    border: 1px solid #64748b;
    padding: 4pt 5pt;
    text-align: left;
}
th {
    background-color: #e2e8f0;
    font-weight: bold;
}
.caption {
    font-size: 8.5pt;
    font-weight: bold;
    color: #334155;
    margin-top: 6pt;
    margin-bottom: 2pt;
}
"""

TC07_HTML = """
<h1>Adaptive Hybrid-Graph RAG (AHG-RAG): Query-Routed Retrieval with Self-Verifying Evidence Chains</h1>
<div class="meta">
  Draft Preprint Manuscript (v0.9, Internal Review Copy — 2025)<br/>
  Authors: M. T. Nguyen, H. Q. Tran, L. A. Pham — Intelligent Systems Lab
</div>

<div class="abstract">
  <strong>Abstract.</strong> Retrieval-Augmented Generation (RAG) mitigates parametric hallucination in Large Language Models,
  yet static single-pass retrieval struggles on multi-hop scientific queries while unconditional graph-augmented or iterative
  retrieval introduces substantial latency and token overhead. We propose <strong>Adaptive Hybrid-Graph RAG (AHG-RAG)</strong>,
  a lightweight three-module pipeline combining: (1) a distilled <em>Query Complexity Router</em> that dynamically selects between
  single-hop hybrid BM25+dense fusion and bounded 2-hop entity-graph expansion; (2) a deterministic <em>Sub-Sentence Evidence
  Verification Gate</em> that checks atomic factual claims against retrieved spans before final decoding; and (3) a
  <em>Confidence-Gated Retrieval Budgeter</em> that halts iterative expansion once sub-question coverage exceeds 0.80.
  On HotpotQA and PubMedQA, AHG-RAG achieves 74.8% Exact Match (+6.2 points over Naive RAG) and 94.6% claim faithfulness
  while reducing end-to-end retrieval latency by 34.2% compared to unconditional iterative reflection loops.
</div>

<h2>1. Introduction and Motivation</h2>
<p>
  Modern scientific question answering requires synthesizing evidence across disparate papers, tables, and terminologies.
  Standard dense RAG pipelines retrieve a fixed top-k set of passages using cosine similarity, frequently missing bridge
  entities in multi-hop questions. Recent paradigms such as Self-RAG (reflective token generation), CRAG (corrective web fallback),
  Adaptive-RAG (classifier-based routing), and GraphRAG (hierarchical community summaries) individually address parts of this gap,
  but either require fine-tuning custom generator checkpoints or incur 3x-5x indexing and inference costs due to global community
  summarization on every corpus update.
</p>
<p>
  AHG-RAG targets practical deployment on medium-scale scientific corpora (10k-500k documents) without fine-tuning the backbone LLM.
  Instead of pre-computing expensive hierarchical community summaries, AHG-RAG constructs an incremental local entity-claim graph
  only for top-ranked candidate chunks when the complexity router flags multi-hop dependency.
</p>

<h2>2. Proposed AHG-RAG Architecture</h2>
<h3>2.1 Dual-Stage Query Complexity Router</h3>
<p>
  A compact 110M-parameter DeBERTa-v3-small classifier scores incoming queries into three tiers:
  <strong>Tier A (Single-Hop Factoid)</strong> executes Reciprocal Rank Fusion (RRF) over BM25 and 768-dim dense embeddings (k=6);
  <strong>Tier B (Multi-Hop Comparative)</strong> triggers hybrid retrieval followed by 2-hop entity-relation expansion over extracted
  (Subject, Relation, Object) triplets;
  <strong>Tier C (Unanswerable / Out-of-Corpus)</strong> triggers an explicit abstention check when maximum calibrated reranker
  score falls below tau = 0.38.
</p>

<h3>2.2 Sub-Sentence Evidence Verification Gate (SEVG)</h3>
<p>
  Before emitting the final response, AHG-RAG segments draft sentences into atomic propositions and verifies lexical and NLI
  entailment overlap against cited source chunks. Propositions with entailment probability below 0.72 are either repaired via
  a single targeted regeneration pass or pruned deterministically, enforcing zero uncited factual claims.
</p>

<h3>2.3 Confidence-Gated Retrieval Budgeter</h3>
<p>
  Unlike fixed-depth iterative RAG that always performs 3 retrieval rounds, AHG-RAG computes per-sub-question evidence coverage
  after each hop and terminates early once coverage >= 0.80 or marginal information gain drops below 0.05.
</p>

<h2>3. Preliminary Experimental Results</h2>
<div class="caption">Table 1: Preliminary evaluation on HotpotQA (500 dev multi-hop questions) and PubMedQA (500 test questions).</div>
<table>
  <thead>
    <tr>
      <th>Method</th>
      <th>HotpotQA EM (%)</th>
      <th>HotpotQA F1 (%)</th>
      <th>PubMedQA Acc (%)</th>
      <th>Faithfulness (%)</th>
      <th>Avg Latency (ms)</th>
    </tr>
  </thead>
  <tbody>
    <tr><td>Naive Dense RAG (k=8)</td><td>68.6</td><td>76.4</td><td>73.2</td><td>84.1</td><td>920</td></tr>
    <tr><td>HyDE + Dense RAG</td><td>70.4</td><td>78.1</td><td>74.8</td><td>86.5</td><td>1,480</td></tr>
    <tr><td>Fixed 3-Loop Iterative RAG</td><td>73.9</td><td>81.7</td><td>77.6</td><td>90.8</td><td>3,620</td></tr>
    <tr><td>Local GraphRAG (no routing)</td><td>74.1</td><td>82.0</td><td>78.1</td><td>91.2</td><td>3,890</td></tr>
    <tr><td><strong>AHG-RAG (Proposed)</strong></td><td><strong>74.8</strong></td><td><strong>82.9</strong></td><td><strong>79.4</strong></td><td><strong>94.6</strong></td><td><strong>2,380</strong></td></tr>
  </tbody>
</table>

<h2>4. Claimed Contributions and Open Limitations</h2>
<p>
  Our draft claims three contributions: (1) combining lightweight DeBERTa complexity routing with on-demand local entity graphs
  instead of global community summaries; (2) deterministic post-generation sub-sentence verification without fine-tuning the LLM;
  and (3) a 34.2% latency reduction over fixed 3-loop iterative RAG (2,380 ms vs 3,620 ms) with higher faithfulness (94.6%).
  Key limitations noted by the authors: the router has not yet been evaluated against strong SOTA baselines such as Self-RAG,
  CRAG, Adaptive-RAG, and HippoRAG on open-domain web retrieval, nor tested on noisy PDF tables or non-English queries.
</p>
"""

TC09_HTML = """
<h1>NovaCore X200 AI Accelerator — Technical Datasheet &amp; Benchmark Brief</h1>
<div class="meta">
  Document ID: NC-X200-DS-2025-R2.1 | Revision 2.1 (March 2025)<br/>
  NovaCore Semiconductor Systems — Data Center AI Compute Division
</div>

<h2>1. Product Overview</h2>
<p>
  The <strong>NovaCore X200</strong> is a data-center AI training and inference accelerator fabricated on TSMC 4nm (4NP)
  technology with CoWoS-S 2.5D packaging. Engineered for large language model (LLM) serving and distributed Transformer
  training, the X200 integrates 144 GB of HBM3e memory delivering 4.8 TB/s aggregate bandwidth, native FP8/BF16 Tensor
  Matrix Engines, and an 800 GB/s bidirectional NovaLink fabric within a 650 W OAM/SXM-compatible thermal envelope.
</p>

<h2>2. Hardware Architecture Specifications</h2>
<div class="caption">Table 1: NovaCore X200 Core Hardware and Memory Specifications.</div>
<table>
  <thead>
    <tr>
      <th>Parameter</th>
      <th>NovaCore X200 Specification</th>
      <th>Notes / Operating Mode</th>
    </tr>
  </thead>
  <tbody>
    <tr><td>Process Technology</td><td>TSMC 4nm (4NP)</td><td>CoWoS-S 2.5D Interposer</td></tr>
    <tr><td>FP8 Tensor Compute (Dense / Sparse)</td><td>1,800 TFLOPS / 3,600 TFLOPS</td><td>With 2:4 structured sparsity</td></tr>
    <tr><td>BF16 / FP16 Tensor Compute (Dense / Sparse)</td><td>920 TFLOPS / 1,840 TFLOPS</td><td>FP32 accumulation</td></tr>
    <tr><td>TF32 Tensor Compute (Dense)</td><td>460 TFLOPS</td><td>Matrix engine</td></tr>
    <tr><td>FP32 Vector Compute</td><td>64.5 TFLOPS</td><td>IEEE-754 standard</td></tr>
    <tr><td>Memory Capacity &amp; Type</td><td>144 GB HBM3e</td><td>6-stack 12-Hi HBM3e</td></tr>
    <tr><td>Memory Bandwidth</td><td>4.80 TB/s</td><td>ECC enabled</td></tr>
    <tr><td>Scale-Up Interconnect (NovaLink)</td><td>800 GB/s bidirectional</td><td>All-to-all 8-chip topology</td></tr>
    <tr><td>Host Interface</td><td>PCIe Gen5 x16 (128 GB/s)</td><td>Bi-directional</td></tr>
    <tr><td>Thermal Design Power (TDP)</td><td>650 W</td><td>Liquid or high-airflow air cooled</td></tr>
  </tbody>
</table>

<h2>3. LLM Inference Benchmarks</h2>
<p>
  All inference measurements were recorded on a single NovaCore X200 accelerator using NovaRT v2.4 with continuous
  batching, PagedAttention, input sequence length (ISL) = 1,024 tokens, output sequence length (OSL) = 512 tokens,
  and concurrency batch size = 32 (except 70B/72B models using FP8 KV-cache).
</p>
<div class="caption">Table 2: Single-Accelerator LLM Inference Throughput, Latency, and Energy Efficiency (ISL=1024, OSL=512, Batch=32).</div>
<table>
  <thead>
    <tr>
      <th>Model</th>
      <th>Precision</th>
      <th>Throughput (tokens/s)</th>
      <th>TTFT p50 (ms)</th>
      <th>TPOT p50 (ms)</th>
      <th>Efficiency (tok/s/W)</th>
    </tr>
  </thead>
  <tbody>
    <tr><td>Llama-3-8B Instruct</td><td>FP8</td><td>4,820.5</td><td>41.2</td><td>6.64</td><td>7.42</td></tr>
    <tr><td>Llama-3-70B Instruct</td><td>FP8</td><td>712.4</td><td>168.5</td><td>44.92</td><td>1.10</td></tr>
    <tr><td>Mixtral-8x7B Instruct</td><td>BF16</td><td>1,645.0</td><td>94.8</td><td>19.45</td><td>2.53</td></tr>
    <tr><td>Qwen2.5-72B Instruct</td><td>FP8</td><td>688.2</td><td>174.1</td><td>46.50</td><td>1.06</td></tr>
  </tbody>
</table>

<h2>4. Training and Multi-Chip Scaling Benchmarks</h2>
<p>
  Distributed training tests were executed on an 8x NovaCore X200 server node connected via full-mesh 800 GB/s NovaLink
  using PyTorch 2.5 + NovaCCL collectives.
</p>
<div class="caption">Table 3: 8-Accelerator Node Training Throughput and Microbenchmark Performance.</div>
<table>
  <thead>
    <tr>
      <th>Workload / Microbenchmark</th>
      <th>Precision</th>
      <th>Measured Result</th>
      <th>Hardware Utilization (MFU / Eff.)</th>
    </tr>
  </thead>
  <tbody>
    <tr><td>Llama-3-70B Pre-training (SeqLen 4096)</td><td>FP8</td><td>942.6 TFLOPS / chip</td><td>52.4% MFU</td></tr>
    <tr><td>Llama-3-70B LoRA Fine-tuning</td><td>BF16</td><td>486.0 TFLOPS / chip</td><td>52.8% MFU</td></tr>
    <tr><td>BERT-Large Pre-training</td><td>BF16</td><td>3,840 sequences/s</td><td>61.2% MFU</td></tr>
    <tr><td>ResNet-50 v1.5 Training</td><td>FP16</td><td>4,620 images/s / chip</td><td>68.5% Eff.</td></tr>
    <tr><td>All-Reduce Collective (1 GB Message)</td><td>FP16</td><td>356.4 GB/s BusBW</td><td>89.1% Link Eff.</td></tr>
  </tbody>
</table>

<h2>5. Deployment Notes</h2>
<p>
  The 144 GB HBM3e capacity allows serving 70B-parameter models in FP8 on a single NovaCore X200 card with over 68 GB
  headroom for KV-cache, eliminating tensor-parallel cross-chip communication latency required by 80 GB accelerators.
  Comparative evaluation against industry reference accelerators (such as NVIDIA H100 SXM5) should account for
  both dense/sparse TFLOPS conventions, HBM capacity/bandwidth differences, and software ecosystem maturity (CUDA/TensorRT-LLM vs NovaRT).
</p>
"""


def _render_html_to_pdf(html: str, output_path: Path) -> None:
    """Render styled HTML document into a clean multi-page PDF via PyMuPDF Story."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    full_html = f"<!DOCTYPE html><html><head><style>{_COMMON_CSS}</style></head><body>{html}</body></html>"
    story = fitz.Story(html=full_html)
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (42, 42, -42, -42)
    writer = fitz.DocumentWriter(str(output_path))
    more = 1
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()


def main() -> None:
    tc07_path = FIXTURES_DIR / "tc07_rag_draft.pdf"
    tc09_path = FIXTURES_DIR / "tc09_hardware_datasheet.pdf"
    _render_html_to_pdf(TC07_HTML, tc07_path)
    _render_html_to_pdf(TC09_HTML, tc09_path)
    print(f"Generated {tc07_path} ({tc07_path.stat().st_size:,} bytes)")
    print(f"Generated {tc09_path} ({tc09_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
