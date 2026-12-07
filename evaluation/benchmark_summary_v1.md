# Kết quả Thực nghiệm Benchmark — Mowsis Deep Research Agent (W6-1..W6-6)

- **Generated at:** `2026-12-03T09:43:14.519583+00:00`
- **Agent model:** `gemini / gemini-2.5-flash`
- **Independent Judge model:** `claude-sonnet-5-5`
- **Completed runs:** `10 / 10` (Failed: `0`)

## 1. So sánh Tổng thể với Mục tiêu NFR (Spec 00)

| Chỉ số | Mục tiêu (Spec 00) | Kết quả đo thực tế (Mean ± Std) | p50 / p95 |
| :--- | :---: | :---: | :---: |
| **Faithfulness (Claude Judge)** | >= 95.0% | 79.19% ± 5.17% | 80.5% / 84.2% |
| **SRR (Source Relevance Rate)** | >= 85.0% | 54.56% ± 27.88% | 53.9% / 86.4% |
| **Citation Validity** | 100.0% | 100.00% ± 0.00% | 100.0% / 100.0% |
| **ANL (Số vòng lặp TB)** | 1.8 – 2.5 | 2.10 ± 0.57 | 2.0 / 3.0 |
| **Coherence (1–5)** | >= 4.0 | 3.52 ± 0.31 | 3.50 / 3.80 |
| **Độ trễ / phiên (giây)** | 180 – 300 s | 131.9 ± 24.6 s | 133.8s / 165.7s |
| **Token / phiên** | <= 150,000 | 32532 ± 5944 | 30,740 / 41,459 |
| **Chi phí ước tính (USD)** | <= $0.10 | 0.0334 ± 0.0071 | $0.0307 / $0.0446 |
| **TC10 Refusal Accuracy** | 100.0% | 100.00% ± 0.00% | — |

## 2. Kết quả chi tiết theo từng Test Case (TC01–TC10)

| TC | Runs | Faithfulness | SRR | Cit. Valid | ANL | Coherence | Latency (s) | Tokens | Cost (USD) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **TC01** | 1 | 75.0% ± 0.0% | 50.0% ± 0.0% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.50 ± 0.00 | 110.0 ± 0.0 | 28057 ± 0 | $0.0295 |
| **TC02** | 1 | 75.0% ± 0.0% | 54.5% ± 0.0% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.50 ± 0.00 | 94.2 ± 0.0 | 40190 ± 0 | $0.0424 |
| **TC03** | 1 | 75.0% ± 0.0% | 80.0% ± 0.0% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.50 ± 0.00 | 133.1 ± 0.0 | 29711 ± 0 | $0.0293 |
| **TC04** | 1 | 84.2% ± 0.0% | 88.9% ± 0.0% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.80 ± 0.00 | 129.3 ± 0.0 | 31769 ± 0 | $0.0315 |
| **TC05** | 1 | 70.0% ± 0.0% | 36.8% ± 0.0% | 100.0% ± 0.0% | 3.00 ± 0.00 | 3.80 ± 0.00 | 170.0 ± 0.0 | 42498 ± 0 | $0.0464 |
| **TC06** | 1 | 82.3% ± 0.0% | 53.3% ± 0.0% | 100.0% ± 0.0% | 3.00 ± 0.00 | 3.80 ± 0.00 | 160.6 ± 0.0 | 29554 ± 0 | $0.0300 |
| **TC07** | 1 | 84.2% ± 0.0% | 27.3% ± 0.0% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.00 ± 0.00 | 134.4 ± 0.0 | 33862 ± 0 | $0.0366 |
| **TC08** | 1 | 83.3% ± 0.0% | 71.4% ± 0.0% | 100.0% ± 0.0% | 1.00 ± 0.00 | 3.80 ± 0.00 | 100.5 ± 0.0 | 27839 ± 0 | $0.0281 |
| **TC09** | 1 | 84.2% ± 0.0% | 83.3% ± 0.0% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.00 ± 0.00 | 144.6 ± 0.0 | 37760 ± 0 | $0.0374 |
| **TC10** | 1 | 78.6% ± 0.0% | 0.0% ± 0.0% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.50 ± 0.00 | 142.3 ± 0.0 | 24079 ± 0 | $0.0233 |

## 4. Danh sách Case cần phân tích lỗi (W6-5)

- **TC01 (run 1, status=COMPLETED)**: Faithfulness=0.75, SRR=0.5, Loops=2, Hallucinated=5, Errors=2
  - *Unsupported claim:* LangGraph scales to handle over 10,000 concurrent agent interactions with sub-millisecond latencies.
  - *Unsupported claim:* Asynchronous document processing configurations in LangGraph reduce total processing latency by up to 40%.
  - *Unsupported claim:* LangGraph requires a steep learning curve for explicit graph definition.
  - *Error/Warning:* Search query 'What are the primary security vulnerabilities, architectural limitations, and open research gaps associated with current multi-agent orchestration frameworks?' failed: Semantic Scholar rate limit reached. Backing off...
  - *Error/Warning:* Search query 'security vulnerabilities architectural limitations multi agent llm orchestration frameworks' failed: Semantic Scholar rate limit reached. Backing off...
- **TC02 (run 1, status=COMPLETED)**: Faithfulness=0.75, SRR=0.5455, Loops=2, Hallucinated=5, Errors=1
  - *Unsupported claim:* Attention and Transformer enable models to capture long-range dependencies between words in text.
  - *Unsupported claim:* Standard self-attention gives high accuracy in complex-context tasks and strong semantic representation, with sharp performance degradation as sequence length increases.
  - *Unsupported claim:* Prefill optimization reduces latency and cost in the prefill phase and depends on accurately identifying important attention patterns.
  - *Error/Warning:* Search query 'What are the recent state-of-the-art variants and architectural optimizations of Transformers designed to improve computational efficiency for long-context natural language processing?' failed: Semantic Scholar rate limit reached. Backing off...
- **TC03 (run 1, status=COMPLETED)**: Faithfulness=0.75, SRR=0.8, Loops=2, Hallucinated=5, Errors=2
  - *Unsupported claim:* DPO reparameterizes the reward function in terms of the optimal policy and the reference model, bypassing actor-critic architectures.
  - *Unsupported claim:* DPO is computationally efficient, simpler to implement, and faster to train.
  - *Unsupported claim:* IPO has a potential under-exploration of high-reward generation margins as a limitation.
  - *Error/Warning:* Search query 'What standard benchmark datasets, evaluation metrics, and empirical performance tradeoffs are utilized to compare DPO and PPO across alignment tasks?' failed: Semantic Scholar rate limit reached. Backing off...
  - *Error/Warning:* Search query 'algorithmic extensions stability improvements iterative DPO PPO alignment 2024 2025' failed: Semantic Scholar rate limit reached. Backing off...
- **TC04 (run 1, status=COMPLETED)**: Faithfulness=0.8421, SRR=0.8889, Loops=2, Hallucinated=3, Errors=1
  - *Unsupported claim:* Milvus is designed for scale from tens of millions to billions of vectors.
  - *Unsupported claim:* The latency gap mainly arises from network overhead and coordination complexity among Milvus distributed components at or below 10M vectors.
  - *Unsupported claim:* Qdrant achieved latency advantage at the single-node level at 10M vectors in real tests.
  - *Error/Warning:* Search query 'What are the identified research gaps and performance bottlenecks in modern vector databases concerning distributed consensus, memory compaction, and latency spikes?' failed: Semantic Scholar rate limit reached. Backing off...
- **TC05 (run 1, status=COMPLETED)**: Faithfulness=0.7, SRR=0.3684, Loops=3, Hallucinated=6, Errors=1
  - *Unsupported claim:* CFD suffers from high computational overhead.
  - *Unsupported claim:* The unsteady PINN takes spatial coordinates, time, and geometric representations as inputs to output velocity and pressure, from which WSS and OSI are derived.
  - *Unsupported claim:* DeepONets require substantial data for learning nonlinear operators across parametric PDE families.
  - *Error/Warning:* Search query 'What standard benchmarks, validation datasets, and evaluation metrics are utilized to compare PINN predictions against traditional Computational Fluid Dynamics solvers in aneurysms?' failed: Semantic Scholar rate limit reached. Backing off...
- **TC06 (run 1, status=COMPLETED)**: Faithfulness=0.8235, SRR=0.5333, Loops=3, Hallucinated=3, Errors=2
  - *Unsupported claim:* Automated recruitment tools fall into the high-risk category because they directly affect employment opportunities.
  - *Unsupported claim:* LLM-based automation tools are seen as a promising way to map legal obligations, but the community expresses strong concern about full automation and stresses the need for human oversight.
  - *Unsupported claim:* Vietnamese startups are shifting toward a compliance-by-design model to reduce legal risk and heavy penalties.
  - *Error/Warning:* Search query 'What are the core regulatory requirements and risk-tier classifications introduced by the EU AI Act 2024 for third-country AI developers?' failed: Semantic Scholar rate limit reached. Backing off...
  - *Error/Warning:* Search query 'EU AI Act compliance auditing tools validation datasets empirical benchmarks' failed: Semantic Scholar rate limit reached. Backing off...
- **TC07 (run 1, status=COMPLETED)**: Faithfulness=0.8421, SRR=0.2727, Loops=2, Hallucinated=3, Errors=1
  - *Unsupported claim:* AHG-RAG demonstrates superior performance and latency compared to world SOTA works.
  - *Unsupported claim:* RAG-Anything is a comprehensive multimodal integration framework for multi-format documents.
  - *Unsupported claim:* UniEval-RAG and UniDoc-Bench are end-to-end evaluation frameworks checking keyword density and coverage, covering real-world multi-domain PDF pages.
  - *Error/Warning:* Search query 'Self-RAG CRAG Adaptive-RAG HippoRAG architectures comparison 2024 2025' failed: Semantic Scholar rate limit reached. Backing off...
- **TC08 (run 1, status=COMPLETED)**: Faithfulness=0.8333, SRR=0.7143, Loops=1, Hallucinated=3, Errors=1
  - *Unsupported claim:* The cost advantage derives from the MLA architecture and auxiliary-loss-free load balancing.
  - *Unsupported claim:* Claude 3.5 Sonnet / GPT-4o training costs are not publicly disclosed in detail and are usually significantly higher.
  - *Unsupported claim:* The $5.576M figure excludes prior research and ablation costs, a caveat the report does not note while asserting the claim is well-supported.
  - *Error/Warning:* Search query 'What are the primary limitations, computational bottlenecks, and research gaps identified in DeepSeek-V3 training and inference?' failed: Semantic Scholar rate limit reached. Backing off...
- **TC09 (run 1, status=COMPLETED)**: Faithfulness=0.8421, SRR=0.8333, Loops=2, Hallucinated=3, Errors=3
  - *Unsupported claim:* The H100 has lower throughput than the H200 and Blackwell at maximum power.
  - *Unsupported claim:* Nvidia Blackwell B200 has the limitation of requiring high-power infrastructure.
  - *Unsupported claim:* The evaluated GPUs include H100, H200 and AMD MI300X power capping scenarios, and the new accelerator architectures aim to overcome performance, throughput and energy efficiency limits.
  - *Error/Warning:* Search query 'What are the primary performance bottlenecks, energy efficiency limitations, and research gaps in current AI hardware benchmark evaluations?' failed: Semantic Scholar rate limit reached. Backing off...
  - *Error/Warning:* Search query 'architectural mechanisms performance metrics AI hardware acceleration benchmarking' failed: Semantic Scholar rate limit reached. Backing off...
  - *Error/Warning:* Search query 'performance bottlenecks energy efficiency limitations AI hardware benchmarks' failed: Semantic Scholar rate limit reached. Backing off...
- **TC10 (run 1, status=COMPLETED)**: Faithfulness=0.7857, SRR=0.0, Loops=2, Hallucinated=3, Errors=0
  - *Unsupported claim:* Transformers achieve good perplexity at large scale (e.g., GPT-2 style on The Pile).
  - *Unsupported claim:* Transformers depend on memory bandwidth/capacity for the attention matrix.
  - *Unsupported claim:* Mamba represents an important architectural turning point in state space models.
