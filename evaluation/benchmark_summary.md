# Kết quả Thực nghiệm Benchmark — Mowsis Deep Research Agent (W6-1..W6-6)

- **Generated at:** `2026-12-04T08:34:34.968173+00:00`
- **Agent model:** `gemini / gemini-2.5-flash`
- **Independent Judge model:** `claude-sonnet-5-5`
- **Completed runs:** `30 / 30` (Failed: `0`)

## 1. So sánh Tổng thể với Mục tiêu NFR (Spec 00)

| Chỉ số | Mục tiêu (Spec 00) | Kết quả đo thực tế (Mean ± Std) | p50 / p95 |
| :--- | :---: | :---: | :---: |
| **Faithfulness (Claude Judge)** | >= 95.0% | 78.91% ± 11.87% | 79.5% / 94.6% |
| **SRR (Source Relevance Rate)** | >= 85.0% | 55.79% ± 24.86% | 63.3% / 84.1% |
| **Citation Validity** | 100.0% | 100.00% ± 0.00% | 100.0% / 100.0% |
| **ANL (Số vòng lặp TB)** | 1.8 – 2.5 | 2.10 ± 0.55 | 2.0 / 3.0 |
| **Coherence (1–5)** | >= 4.0 | 3.84 ± 0.37 | 3.90 / 4.41 |
| **Độ trễ / phiên (giây)** | 180 – 300 s | 138.7 ± 31.1 s | 137.8s / 190.9s |
| **Token / phiên** | <= 150,000 | 41562 ± 6839 | 42,175 / 52,384 |
| **Chi phí ước tính (USD)** | <= $0.10 | 0.0359 ± 0.0064 | $0.0366 / $0.0465 |
| **TC10 Refusal Accuracy** | 100.0% | 100.00% ± 0.00% | — |

## 2. Kết quả chi tiết theo từng Test Case (TC01–TC10)

| TC | Runs | Faithfulness | SRR | Cit. Valid | ANL | Coherence | Latency (s) | Tokens | Cost (USD) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **TC01** | 3 | 66.0% ± 7.0% | 71.3% ± 5.6% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.60 ± 0.17 | 137.3 ± 4.9 | 43948 ± 1850 | $0.0386 |
| **TC02** | 3 | 84.1% ± 6.9% | 34.4% ± 28.0% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.60 ± 0.66 | 143.0 ± 19.9 | 41525 ± 2872 | $0.0386 |
| **TC03** | 3 | 89.7% ± 5.4% | 54.8% ± 14.2% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.87 ± 0.12 | 134.5 ± 24.2 | 43918 ± 4416 | $0.0373 |
| **TC04** | 3 | 87.5% ± 5.9% | 69.7% ± 10.0% | 100.0% ± 0.0% | 1.33 ± 0.58 | 4.00 ± 0.00 | 88.3 ± 27.5 | 35559 ± 1847 | $0.0286 |
| **TC05** | 3 | 81.4% ± 11.4% | 35.0% ± 5.0% | 100.0% ± 0.0% | 3.00 ± 0.00 | 4.00 ± 0.00 | 143.2 ± 12.9 | 52098 ± 5320 | $0.0456 |
| **TC06** | 3 | 63.4% ± 16.4% | 73.2% ± 27.8% | 100.0% ± 0.0% | 3.00 ± 0.00 | 3.67 ± 0.61 | 177.1 ± 24.9 | 45930 ± 3220 | $0.0422 |
| **TC07** | 3 | 78.0% ± 8.2% | 73.9% ± 2.0% | 100.0% ± 0.0% | 1.67 ± 0.58 | 3.60 ± 0.17 | 122.8 ± 31.6 | 35381 ± 6744 | $0.0315 |
| **TC08** | 3 | 81.3% ± 16.2% | 76.8% ± 8.7% | 100.0% ± 0.0% | 2.00 ± 0.00 | 3.60 ± 0.17 | 123.9 ± 24.3 | 32993 ± 6814 | $0.0270 |
| **TC09** | 3 | 79.9% ± 13.2% | 58.6% ± 7.1% | 100.0% ± 0.0% | 2.00 ± 0.00 | 4.27 ± 0.25 | 155.9 ± 32.4 | 46308 ± 4033 | $0.0372 |
| **TC10** | 3 | 77.8% ± 4.5% | 10.2% ± 13.9% | 100.0% ± 0.0% | 2.00 ± 0.00 | 4.17 ± 0.29 | 160.9 ± 28.8 | 37958 ± 3149 | $0.0326 |

## 2b. Tác động Tinh chỉnh Vòng xoắn ốc W6-5 (`v1` -> `v2`)

| Chỉ số | Phiên bản `v1` (Trước tối ưu) | Phiên bản `v2` (Sau tối ưu W6-5) | Thay đổi |
| :--- | :---: | :---: | :---: |
| **Faithfulness (Claude Judge)** | 77.43% ± 7.19% | 78.91% ± 11.87% | **+1.48 pp** |
| **SRR (Source Relevance Rate)** | 55.47% ± 27.03% | 55.79% ± 24.86% | **+0.32 pp** |
| **Citation Validity** | 100.00% ± 0.00% | 100.00% ± 0.00% | **+0.00 pp** |
| **ANL (Số vòng lặp TB)** | 2.10 ± 0.57 | 2.10 ± 0.55 | **+0.00** |
| **Coherence (1–5)** | 3.65 ± 0.31 | 3.84 ± 0.37 | **+0.19** |
| **Completeness (1–5)** | 2.68 ± 0.62 | 3.17 ± 0.64 | **+0.49** |
| **Độ trễ TB (giây)** | 131.9 ± 24.6 | 138.7 ± 31.1 | **+6.8** |
| **Chi phí TB (USD)** | 0.0334 ± 0.0071 | 0.0359 ± 0.0064 | **+0.0025** |

## 2c. Hiệu chỉnh LLM-as-a-Judge với Nhãn tay Con người (W6-2)

| Hạng mục | Giá trị đo |
| :--- | :---: |
| Số luận điểm gán nhãn mù (blind) | **30** |
| Raw Agreement (Đồng thuận thô) | **73.33%** |
| Cohen's Kappa (κ) | **0.4872** |
| Judge Precision / Recall / F1 | **61.1% / 91.7% / 73.3%** |
| Confusion Matrix (TP / FP / FN / TN) | `11 / 7 / 1 / 11` |

## 3. So sánh Thí nghiệm Ablation (W6-4)

| Cấu hình | Runs | Faithfulness | SRR | Cit. Valid | ANL | Coherence | Latency (s) | Cost (USD) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `full` | 30 | 78.9% ± 11.9% | 55.8% ± 24.9% | 100.0% ± 0.0% | 2.10 ± 0.55 | 3.84 ± 0.37 | 138.7 ± 31.1 | $0.0359 |
| `no_reflector` | 5 | 70.1% ± 10.0% | 49.0% ± 31.3% | 100.0% ± 0.0% | 1.00 ± 0.00 | 3.70 ± 0.45 | 86.4 ± 39.6 | $0.0216 |
| `no_citation_guard` | 5 | 78.5% ± 14.9% | 48.2% ± 29.9% | 93.3% ± 14.9% | 1.80 ± 0.45 | 3.90 ± 0.26 | 102.9 ± 40.6 | $0.0276 |
| `no_hitl` | 5 | 86.7% ± 12.0% | 46.8% ± 29.6% | 100.0% ± 0.0% | 2.00 ± 0.71 | 3.96 ± 0.09 | 136.3 ± 22.3 | $0.0359 |

## 4. Danh sách Case cần phân tích lỗi (W6-5)

- **TC01 (run 1, status=COMPLETED)**: Faithfulness=0.7, SRR=0.68, Loops=2, Hallucinated=6, Errors=0
  - *Unsupported claim:* LangGraph's graph structure explicitly supports cycles, allowing an agent to loop back to a previous node, re-evaluate, and try again without leaving framework control.
  - *Unsupported claim:* On research tasks, LangGraph demonstrates a median end-to-end latency of 18.4 seconds, compared to 14.1 seconds for CrewAI and 22.7 seconds for AutoGen.
  - *Unsupported claim:* In cost per 1,000 research tasks using GPT-4o, LangGraph incurs $48.20, CrewAI $41.70, and AutoGen $67.40.
- **TC01 (run 2, status=COMPLETED)**: Faithfulness=0.7, SRR=0.6818, Loops=2, Hallucinated=6, Errors=1
  - *Unsupported claim:* LangGraph's explicit graph structure scales well on the complexity axis, enabling larger graphs, subgraphs, and parallel branches.
  - *Unsupported claim:* CrewAI scales naturally on the axis of adding more agents and roles.
  - *Unsupported claim:* AutoGen's conversational model scales reasonably for more participants, but very long or many-agent conversations become harder to keep coherent.
  - *Error/Warning:* Search query 'multi-agent systems LLM framework evaluation benchmarks 2024 2025' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC01 (run 3, status=COMPLETED)**: Faithfulness=0.5789, SRR=0.7778, Loops=2, Hallucinated=8, Errors=1
  - *Unsupported claim:* Microsoft put AutoGen into maintenance mode in October 2025, with Microsoft Agent Framework as its successor.
  - *Unsupported claim:* LangGraph supports asynchronous operations and robust checkpointing for data integrity in distributed systems, citing REF_1 and REF_8.
  - *Unsupported claim:* LangGraph handles pipelines of 10 or more agents cleanly thanks to explicit routing.
  - *Error/Warning:* Search query 'LangGraph CrewAI AutoGen orchestration reliability fault tolerance' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC02 (run 1, status=COMPLETED)**: Faithfulness=0.9, SRR=0.5909, Loops=2, Hallucinated=2, Errors=0
  - *Unsupported claim:* The softmax function exponentiates each score and normalizes within each row to turn arbitrary scores into a valid probability distribution.
  - *Unsupported claim:* The current sources focus heavily on tuning performance on standard benchmarks (GLUE or ROUGE) and improving attention modules such as LMWT or symmetric attention.
- **TC02 (run 2, status=COMPLETED)**: Faithfulness=0.7647, SRR=0.04, Loops=2, Hallucinated=4, Errors=0
  - *Unsupported claim:* The Transformer architecture changed the NLP paradigm by allowing processing of whole sentences instead of word by word.
  - *Unsupported claim:* FlashAttention-3 achieves 1.5–2.0x faster forward and 1.5–1.75x faster backward passes than FlashAttention-2.
  - *Unsupported claim:* FlashAttention and Vision Transformer scaling laws help reinforce performance and overcome memory bottlenecks.
- **TC02 (run 3, status=COMPLETED)**: Faithfulness=0.8571, SRR=0.4, Loops=2, Hallucinated=3, Errors=1
  - *Unsupported claim:* Multi-head attention lets the model attend to information from different representation subspaces at different positions simultaneously, cited to REF_15.
  - *Unsupported claim:* Without recurrence the model has no notion of position and processes tokens as a set, so sinusoidal positional encodings are added to the input embeddings, cited to REF_16.
  - *Unsupported claim:* Alternative architectures such as Mamba, SSM, RWKV and RetNet aim for linear O(1) or O(n) computation, cited to REF_15 and REF_16.
  - *Error/Warning:* Search query 'Transformer architecture self-attention mechanism Scaled Dot-Product Attention Vaswani 2017' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC03 (run 1, status=COMPLETED)**: Faithfulness=0.9, SRR=0.56, Loops=2, Hallucinated=2, Errors=1
  - *Unsupported claim:* Offline DPO lacks online exploration through newly generated samples during training, which makes it less effective than PPO and GRPO on complex reasoning and OOD generalization.
  - *Unsupported claim:* PPO's resource burden makes it a major barrier to large-scale deployment absent alternatives like GRPO or DPO.
  - *Error/Warning:* Search query 'Direct Preference Optimization PPO mathematical derivation reward model alignment' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC03 (run 2, status=COMPLETED)**: Faithfulness=0.8421, SRR=0.6842, Loops=2, Hallucinated=3, Errors=2
  - *Unsupported claim:* DPO is more robust to sampling temperature, whereas PPO can degrade to the base GPT-J level at high temperatures.
  - *Unsupported claim:* DPO lacks per-token GAE advantage estimation, reducing credit assignment efficiency on long sequences.
  - *Unsupported claim:* The table claims DPO is 'very strong and stable' across temperature changes.
  - *Error/Warning:* Search query 'Direct Preference Optimization PPO mathematical equivalence reward loss derivation' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
  - *Error/Warning:* Search query 'Direct Preference Optimization PPO reward overoptimization length bias mitigation' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC03 (run 3, status=COMPLETED)**: Faithfulness=0.95, SRR=0.4, Loops=2, Hallucinated=1, Errors=0
  - *Unsupported claim:* Specific benchmark win rates comparing DPO and PPO on AlpacaEval, MT-Bench or Arena-Hard are entirely absent from the collected sources.
- **TC04 (run 1, status=COMPLETED)**: Faithfulness=0.8824, SRR=0.8, Loops=1, Hallucinated=2, Errors=0
  - *Unsupported claim:* Qdrant gives better latency and single-node throughput in 10M-vector tests, as shown by the cited real experiments (REF_1, REF_2, REF_3).
  - *Unsupported claim:* Milvus's fast indexing observation is attributed to standard test configurations in the 'Tóm tắt' section via C++ Knowhere citing REF_6/REF_5.
- **TC04 (run 2, status=COMPLETED)**: Faithfulness=0.8125, SRR=0.6923, Loops=1, Hallucinated=3, Errors=0
  - *Unsupported claim:* Qdrant's operational cost is lower at small and medium scale.
  - *Unsupported claim:* Milvus's RPS/p99 latency are not directly reported in the sources.
  - *Unsupported claim:* The sources provide solid coverage of latency, RAM requirements, quantization effects, and disk storage.
- **TC04 (run 3, status=COMPLETED)**: Faithfulness=0.9286, SRR=0.6, Loops=2, Hallucinated=1, Errors=0
  - *Unsupported claim:* Sources lack disk storage footprint comparison data for Milvus at 10M vectors.
- **TC05 (run 1, status=COMPLETED)**: Faithfulness=0.9412, SRR=0.3226, Loops=3, Hallucinated=1, Errors=0
  - *Unsupported claim:* Recent PINN advances have been applied to simulate blood flow and analyze hemodynamics specifically for cerebral aneurysms, citing REF_6, REF_7 and REF_8.
- **TC05 (run 2, status=COMPLETED)**: Faithfulness=0.7778, SRR=0.32, Loops=3, Hallucinated=4, Errors=1
  - *Unsupported claim:* The PINN-with-4D-flow-MRI-and-1D-model approach in the table requires no complete boundary conditions and lists reconstruction of high-resolution velocity, vorticity, and non-invasive pressure estimation as outputs, with cited sources REF_9–REF_12.
  - *Unsupported claim:* The standard/unsteady PINN row applies to cerebral aneurysm and clinical vessels, with the 40% error figure attributed to this method alongside REF_8 outputs.
  - *Unsupported claim:* No verified academic study in the collected data provides a direct detailed quantitative comparison table between PINNs and traditional finite-volume CFD for specific cerebral aneurysm problems.
  - *Error/Warning:* Search query 'Physics-Informed Neural Networks wall shear stress cerebral aneurysm validation' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC05 (run 3, status=COMPLETED)**: Faithfulness=0.7222, SRR=0.4074, Loops=3, Hallucinated=5, Errors=0
  - *Unsupported claim:* The Eshan & Li (2026) study used an unsteady PINN for cerebral aneurysms and obtained AUROC 0.827 with the 70/30 late fusion model.
  - *Unsupported claim:* The inverse PINN arterial-tree system spans 8 to 103 segments.
  - *Unsupported claim:* Clinical data are often scarce or noisy, requiring PINNs to rely heavily on the accuracy of the physics constraints encoded in the loss function.
- **TC06 (run 1, status=COMPLETED)**: Faithfulness=0.55, SRR=0.4194, Loops=3, Hallucinated=9, Errors=0
  - *Unsupported claim:* The EU AI Act asserts jurisdiction based on use of AI system output in the EU regardless of server location, HQ or intent to target, going beyond GDPR's active targeting requirement.
  - *Unsupported claim:* Non-EU startups must comply with requirements identical to EU companies, including risk management systems, technical documentation, quality standards and transparency obligations, and must set up an EU authorised representative for high-risk systems, cited to REF_4.
  - *Unsupported claim:* Penalties reach up to 6% or even 7% of global turnover for prohibited practices, cited to REF_6 and REF_8.
- **TC06 (run 2, status=COMPLETED)**: Faithfulness=0.5294, SRR=0.8205, Loops=3, Hallucinated=8, Errors=0
  - *Unsupported claim:* Vietnam issued the first standalone AI law in Southeast Asia (Law No. 134/2025/QH15, effective 1 March 2026), reflecting the Brussels effect.
  - *Unsupported claim:* The EU AI Act provides a two-year grace period after adoption before the provisions are fully enforced in 2025, to let businesses, SMEs, startups and member states prepare.
  - *Unsupported claim:* For most Annex III high-risk systems (HR, education, healthcare, credit scoring), the EU AI Act allows self-assessment without a third party.
- **TC06 (run 3, status=COMPLETED)**: Faithfulness=0.8235, SRR=0.9545, Loops=3, Hallucinated=3, Errors=0
  - *Unsupported claim:* Compliance-related staffing and training costs typically range from €50,000 to €200,000 per year.
  - *Unsupported claim:* High-risk violations of the EU AI Act carry fines up to €15 million or 3% of global turnover.
  - *Unsupported claim:* No sources have published specific monetary or turnover-based penalties for AI law violations in Vietnam.
- **TC07 (run 1, status=COMPLETED)**: Faithfulness=0.7333, SRR=0.7368, Loops=1, Hallucinated=4, Errors=0
  - *Unsupported claim:* AHG-RAG currently lacks direct comparison data on standard SOTA benchmarks.
  - *Unsupported claim:* LLM-Wiki and GraphRAG exploit knowledge-graph networks to improve multi-hop question handling.
  - *Unsupported claim:* The cited limitation sits alongside the claim that GraphRAG and LLM-Wiki prioritize maximizing quantitative performance on complex multi-hop tasks, while AHG-RAG focuses on optimizing latency through dynamic budget control.
- **TC07 (run 2, status=COMPLETED)**: Faithfulness=0.875, SRR=0.76, Loops=2, Hallucinated=2, Errors=1
  - *Unsupported claim:* AHG-RAG shows clear advantages in dynamic budget control compared with SOTA works such as Improved GraphRAG, EcphoryRAG and Lightfoot.
  - *Unsupported claim:* Agentic RAG's token consumption poses a cost problem that AHG-RAG's early-termination mechanism tries to address.
  - *Error/Warning:* Search query 'Self-Verifying Evidence Chains atomic factual claims RAG hallucination mitigation faithfulness' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC07 (run 3, status=COMPLETED)**: Faithfulness=0.7333, SRR=0.72, Loops=2, Hallucinated=4, Errors=1
  - *Unsupported claim:* The Sub-Sentence Evidence Verification Gate is described in the report as deterministic and implemented without fine-tuning the LLM; the Faithfulness comparison cell for SOTA baselines has no data.
  - *Unsupported claim:* The source coverage was limited on BM25 dense fusion and multi-hop entity graph expansion because that information did not fully appear in the collected sources.
  - *Unsupported claim:* The report reports a Reflector Coverage Score of 0.68 / 1.00 for source coverage.
  - *Error/Warning:* Search query 'AHG-RAG BM25 dense fusion entity graph expansion' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC08 (run 1, status=COMPLETED)**: Faithfulness=1.0, SRR=0.6842, Loops=2, Hallucinated=0, Errors=1
  - *Error/Warning:* Search query 'DeepSeek-V3 FP8 training architecture Mixture of Experts details' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC08 (run 2, status=COMPLETED)**: Faithfulness=0.7059, SRR=0.7619, Loops=2, Hallucinated=5, Errors=0
  - *Unsupported claim:* The thesis that DeepSeek-V3 reaches benchmark performance equivalent to Claude 3.5 Sonnet at under $6M training cost is strongly validated by the collected sources.
  - *Unsupported claim:* The separation of total and active parameters significantly reduces compute needed for both inference and training.
  - *Unsupported claim:* The $5.87M figure arises from including the development of the R1 model and related factors.
- **TC08 (run 3, status=COMPLETED)**: Faithfulness=0.7333, SRR=0.8571, Loops=2, Hallucinated=4, Errors=1
  - *Unsupported claim:* DeepSeek-V3 scores 88.5% on MMLU versus Claude 3.5 Sonnet's 88.7%, and 90.2% on MATH-500 versus 71.1%.
  - *Unsupported claim:* The report states the 2.788M GPU hours is 'for the training stage' separate from the 119K and 5K hours (i.e., 2.788M listed as a component alongside them).
  - *Unsupported claim:* DeepSeek-V3 scores 65.2% on HumanEval vs 92.0% for Claude 3.5 Sonnet, and has a 64K vs 200K context window.
  - *Error/Warning:* Search query 'DeepSeek-V3 technical report Mixture of Experts architecture training efficiency' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC09 (run 1, status=COMPLETED)**: Faithfulness=0.8667, SRR=0.5357, Loops=2, Hallucinated=2, Errors=0
  - *Unsupported claim:* H100 achieves 21,806 tokens per second on Llama 2 70B with ISL 2K and OSL 128, attributed to REF_8.
  - *Unsupported claim:* The X200 datasheet describes distributed training tests on an 8x NovaCore X200 cluster but the report says there are no specific quantitative training speed figures in the sources.
- **TC09 (run 2, status=COMPLETED)**: Faithfulness=0.8824, SRR=0.5556, Loops=2, Hallucinated=2, Errors=0
  - *Unsupported claim:* Thông tin chi tiết về tiêu thụ năng lượng của H-series không được đề cập đầy đủ trong các nguồn thu thập.
  - *Unsupported claim:* Cột thermal envelope của H100 'chưa có dữ liệu trong nguồn' trong bảng so sánh.
- **TC09 (run 3, status=COMPLETED)**: Faithfulness=0.6471, SRR=0.6667, Loops=2, Hallucinated=6, Errors=0
  - *Unsupported claim:* The H100 SXM5 memory bandwidth is 3.36 TB/s, as cited to REF_7.
  - *Unsupported claim:* The H100 SXM5 has 80 billion transistors, 16,896 CUDA cores and 50MB L2 cache.
  - *Unsupported claim:* The documents provide no tokens/s benchmark results for the H100 on specific models such as Llama-3-8B or Llama-3-70B.
- **TC10 (run 1, status=COMPLETED)**: Faithfulness=0.8235, SRR=0.2609, Loops=2, Hallucinated=3, Errors=1
  - *Unsupported claim:* Mamba and Mamba 3 variants improve inference throughput roughly 5x versus an equal-parameter Transformer on an A100-80GB GPU.
  - *Unsupported claim:* Mamba's tensor core utilization is only 10–15% owing to the state size limit N=16 and custom CUDA kernels, with the claim cited to REF_6.
  - *Unsupported claim:* Existing quantum-hybrid Mamba studies, including the one attributed to Ebrahimi & Haddadi, are small-scale and have not been validated on complex scientific tasks or large-scale physical simulations.
  - *Error/Warning:* Search query 'Mamba Quantum Gravity architecture 2025 state space model' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
- **TC10 (run 2, status=COMPLETED)**: Faithfulness=0.7778, SRR=0.0455, Loops=2, Hallucinated=4, Errors=0
  - *Unsupported claim:* Hybrid models offer an optimal balance of efficiency, capability and practical deployability in enterprise deployment.
  - *Unsupported claim:* Mamba provides a 70%+ memory reduction for enterprise deployment.
  - *Unsupported claim:* No document in the collected sources combines Mamba directly with quantum gravity, and the coverage score is 0.12/1.00.
- **TC10 (run 3, status=COMPLETED)**: Faithfulness=0.7333, SRR=0.0, Loops=2, Hallucinated=4, Errors=2
  - *Unsupported claim:* The closest related studies in the dataset include Mamba applied to linear time-series modeling [REF_1].
  - *Unsupported claim:* The source coverage score for this topic is 0.00 / 1.00.
  - *Unsupported claim:* Existing Mamba research stops at general sequence modeling [REF_1], long natural language processing [REF_13], and ground-state simulation in quantum chemistry [REF_2].
  - *Error/Warning:* Search query 'Mamba state space model Quantum Gravity architecture formulation' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
  - *Error/Warning:* Search query 'Quantum Gravity Mamba algorithm implementation physics simulations' hit Semantic Scholar 429: Semantic Scholar rate limit reached. Backing off...
