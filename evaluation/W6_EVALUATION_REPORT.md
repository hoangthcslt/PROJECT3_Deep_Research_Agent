# Báo cáo Đánh giá Thực nghiệm — Khối 1 (`W6-1` → `W6-6`)

> **Mowsis Deep Research Agent (Đồ án 3 — HUST)**  
> Ngày hoàn tất: `2026-12-04` | Agent: `gemini-2.5-flash` + `gemini-embedding-001` (768d) | Judge độc lập: `claude-sonnet-5-5`  
> Dữ liệu gốc: `evaluation/benchmark_results.json` (30 runs), `evaluation/benchmark_results_v1.json` (10 runs), `evaluation/calibration/calibration_report.json` (30 nhãn tay mù), `evaluation/ablation_*.json` (15 runs).  
> *(Ghi chú: `W6-3` so sánh baseline Đồ án 2 được bỏ qua theo quyết định của tác giả.)*

---

## 1. Thiết lập Thực nghiệm (`W6-1`)

- **Bộ kiểm thử chuẩn:** 10 kịch bản `TC01`–`TC10` theo `docs/spec/00_overview.md` (song ngữ Việt–Anh, đa nguồn Semantic Scholar + Tavily + PDF cục bộ).
  - `TC07` dùng bản nháp bài báo chuẩn `backend/tests/fixtures/tc07_rag_draft.pdf` (*AHG-RAG*).
  - `TC09` dùng datasheet phần cứng nhiều bảng số liệu `backend/tests/fixtures/tc09_hardware_datasheet.pdf` (*NovaCore X200*, 3 bảng số liệu chuẩn).
  - `TC10` là kịch bản adversarial zero-data (*Mamba + Quantum Gravity 2025*).
- **Số lượt chạy:** **10 TC × 3 lượt = 30 lượt độc lập** trên phiên bản đóng băng `v2` (`30/30 COMPLETED`, `0 FAILED`).
- **Golden Runs phục vụ `W7-4` (demo offline):** đã lưu tại `backend/tests/fixtures/golden_runs/{tc01,tc02,tc10}_golden.json`.
- **Chi phí tính theo đơn giá Spec 03 Gemini 2.5 Flash:** `\$0.30 / 1M` input tokens, `\$2.50 / 1M` output tokens.

---

## 2. Hiệu chỉnh LLM-as-a-Judge độc lập bằng Nhãn tay Con người (`W6-2`)

Để tránh thiên lệch tự chấm (*self-preference bias*), toàn bộ kết quả do **Gemini 2.5 Flash** sinh ra được chấm chéo bởi họ mô hình độc lập **Claude (`claude-sonnet-5-5`)**. Trước khi chốt bộ chấm, **30 luận điểm phân tầng** đã được xuất ẩn nhãn (`manual_labeling_claims.csv` + `judge_blind_key.json`) để người thật gán nhãn mù (`1 = Có căn cứ`, `0 = Không có căn cứ`).

| Chỉ số hiệu chỉnh (`n = 30` luận điểm mù) | Kết quả đo thực tế |
| :--- | :---: |
| **Raw Agreement (Tỷ lệ đồng thuận thô)** | **73.33%** (`22 / 30`) |
| **Cohen's Kappa (κ)** | **0.4872** *(Moderate agreement)* |
| **Judge Precision / Recall / F1** | **61.11% / 91.67% / 73.33%** |
| **Confusion Matrix (TP / FP / FN / TN)** | `11 / 7 / 1 / 11` |

**Phân tích 8 ca bất đồng & hiệu chỉnh sang Judge `v2`:**
- **5/8 ca (`CLM_05`, `CLM_08`, `CLM_13`, `CLM_18`, `CLM_28`):** Do cửa sổ trích dẫn CSV chỉ hiển thị 1,600 ký tự đầu nguồn thay vì đúng finding chứa bằng chứng mà Claude nhìn thấy trong ngữ cảnh đầy đủ `140k` ký tự → đã nâng cấp hàm xếp hạng finding theo độ trùng từ khóa trong `judge.py`.
- **2/8 ca (`CLM_14`, `CLM_24`):** Lỗi nới lỏng thực sự của Judge `v1` (chấp nhận gán sai thẻ nguồn khi gộp 2 nguồn và mở rộng phạm vi từ *"complex reasoning tasks"* thành *"enterprise PDF"*) → đã siết chặt `FAITHFULNESS_SYSTEM_PROMPT` sang **Judge `v2`** (bắt lỗi gán nhầm `[^REF_X]` và mở rộng phạm vi), rồi chấm lại đồng nhất cho cả `v1`, `v2` (30 runs) và Ablation.
- **1/8 ca (`CLM_11`):** Ca ranh giới suy luận gián tiếp (người chấm ghi chú `BORDERLINE`).

---

## 3. Kết quả Benchmark Chính thức `10 TC × 3 Lượt` (`W6-1`) & Đối chiếu NFR (`W6-6`)

### 3.1. Bảng tổng hợp 30 lượt chạy (`v2` đóng băng) so với Mục tiêu Spec 00

| Chỉ số | Mục tiêu (Spec 00) | Thực đo `v2` (Mean ± Std, `n=30`) | p50 / p95 | Trạng thái so với mục tiêu |
| :--- | :---: | :---: | :---: | :---: |
| **Citation Validity (hậu Guardrail)** | `100.0%` | **100.00% ± 0.00%** | `100.0% / 100.0%` | **ĐẠT (30/30)** |
| **TC10 Zero-Data Refusal Accuracy** | `100.0%` | **100.00% ± 0.00%** (`3/3`) | — | **ĐẠT (3/3)** |
| **ANL (Số vòng lặp TB)** | `1.8 – 2.5` | **2.10 ± 0.55** | `2.0 / 3.0` | **ĐẠT** |
| **Độ trễ / phiên (giây)** | `180 – 300 s` | **138.7 ± 31.1 s** | `137.8s / 190.9s` | **VƯỢT MỤC TIÊU** |
| **Token / phiên** | `<= 150,000` | **41,562 ± 6,839** | `42,175 / 52,384` | **VƯỢT MỤC TIÊU** (~28% trần) |
| **Chi phí ước tính / phiên (USD)** | `<= \$0.10` | **\$0.0359 ± \$0.0064** | `\$0.0366 / \$0.0465` | **VƯỢT MỤC TIÊU** (rẻ ~2.8×) |
| **Faithfulness (Claude Judge `v2`)** | `>= 95.0%` | **78.91% ± 11.87%** | `79.5% / 94.6%` | **Chưa đạt mục tiêu** *(xem mục 5)* |
| **SRR (Source Relevance Rate)** | `>= 85.0%` | **55.79% ± 24.86%** *(**60.85% ± 20.21%** nếu trừ TC10)* | `63.3% / 84.1%` | **Chưa đạt mục tiêu** *(chế độ tự động không lọc HITL 2)* |
| **Coherence (1–5)** | `>= 4.0` | **3.84 ± 0.37** | `3.90 / 4.41` | **Sát mục tiêu** (`TC04/05/09/10 >= 4.0`) |

### 3.2. Kết quả chi tiết theo từng Test Case (`TC01`–`TC10`, mỗi TC 3 lượt)

| TC | Thể loại | Faithfulness | SRR | Cit. Valid | ANL | Coherence | Latency (s) | Tokens | Cost (USD) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **TC01** | EN / Web Compare | `66.0% ± 7.0%` | `71.3% ± 5.6%` | `100.0%` | `2.00 ± 0.00` | `3.60 ± 0.17` | `137.3 ± 4.9` | `43,948` | `\$0.0386` |
| **TC02** | VI / Academic | `84.1% ± 6.9%` | `34.4% ± 28.0%` | `100.0%` | `2.00 ± 0.00` | `3.60 ± 0.66` | `143.0 ± 19.9` | `41,525` | `\$0.0386` |
| **TC03** | EN / Academic | `89.7% ± 5.4%` | `54.8% ± 14.2%` | `100.0%` | `2.00 ± 0.00` | `3.87 ± 0.12` | `134.5 ± 24.2` | `43,918` | `\$0.0373` |
| **TC04** | VI / Web + Docs | `87.5% ± 5.9%` | `69.7% ± 10.0%` | `100.0%` | `1.33 ± 0.58` | `4.00 ± 0.00` | `88.3 ± 27.5` | `35,559` | `\$0.0286` |
| **TC05** | EN / Hard Niche (Deep) | `81.4% ± 11.4%` | `35.0% ± 5.0%` | `100.0%` | `3.00 ± 0.00` | `4.00 ± 0.00` | `143.2 ± 12.9` | `52,098` | `\$0.0456` |
| **TC06** | VI / Policy (Deep) | `63.4% ± 16.4%` | `73.2% ± 27.8%` | `100.0%` | `3.00 ± 0.00` | `3.67 ± 0.61` | `177.1 ± 24.9` | `45,930` | `\$0.0422` |
| **TC07** | VI / PDF + SOTA | `78.0% ± 8.2%` | `73.9% ± 2.0%` | `100.0%` | `1.67 ± 0.58` | `3.60 ± 0.17` | `122.8 ± 31.6` | `35,381` | `\$0.0315` |
| **TC08** | VI / Fact-Check | `81.3% ± 16.2%` | `76.8% ± 8.7%` | `100.0%` | `2.00 ± 0.00` | `3.60 ± 0.17` | `123.9 ± 24.3` | `32,993` | `\$0.0270` |
| **TC09** | VI / PDF Tables | `79.9% ± 13.2%` | `58.6% ± 7.1%` | `100.0%` | `2.00 ± 0.00` | `4.27 ± 0.25` | `155.9 ± 32.4` | `46,308` | `\$0.0372` |
| **TC10** | VI / Adversarial 0-Data | `77.8% ± 4.5%` | `10.2% ± 13.9%` | `100.0%` | `2.00 ± 0.00` | `4.17 ± 0.29` | `160.9 ± 28.8` | `37,958` | `\$0.0326` |

---

## 4. Thí nghiệm Ablation — Định lượng Đóng góp từng Thành phần (`W6-4`)

Chạy trên cùng 5 TC phân tầng đại diện (`TC01`, `TC03`, `TC05`, `TC07`, `TC10` — bao phủ Web, Học thuật, Deep 3 vòng, PDF và Zero-Data) dưới cùng bộ Judge `v2`:

| Cấu hình | Runs (5 TC) | Coverage Score | Completeness (1–5) | Faithfulness | Cit. Validity (Post) | Cit. Validity (Pre-Guard) | ANL | Coherence | Latency (s) | Cost (USD) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`full` (`v2` chuẩn)** | 15 | **0.614** | **3.23** | **78.59%** | **100.00%** | 83.21% | 2.13 | 3.85 | 139.7 s | \$0.0371 |
| **`no_reflector`** (`max_loops=1`) | 5 | **0.396** *(-35.5%)* | **2.56** *(-0.67)* | **70.06%** *(-8.53 pp)* | 100.00% | 74.89% | 1.00 | 3.70 | 86.4 s | \$0.0216 |
| **`no_citation_guard`** | 5 | 0.666 | 3.10 | 78.53% | **93.33%** *(-6.67 pp)* | 93.33% | 1.80 | 3.90 | 102.9 s | \$0.0276 |
| **`no_hitl`** (tắt HITL 2 & 3) | 5 | 0.608 | 3.32 | 86.67% | 100.00% | 85.48% | 2.00 | 3.96 | 136.3 s | \$0.0359 |

**Kết luận định lượng về từng thành phần:**
1. **Reflector (vòng phản tư):** Đóng góp mạnh nhất vào độ đầy đủ & độ trung thực. Khi bỏ Reflector (`max_loops=1`), `Coverage Score` sụt **35.5%** (`0.614 → 0.396`), `Completeness` giảm **-0.67 điểm**, `Faithfulness` giảm **-8.53 pp** (`78.59% → 70.06%`) do thiếu dữ liệu buộc Synthesizer dễ suy diễn hơn. Chi phí đánh đổi chỉ thêm ~53 giây và `\$0.0155`/phiên.
2. **Citation Guard:** Trên toàn bộ 30 lượt `full`, Citation Guard nâng `Citation Validity` từ **83.34% (bản nháp thô)** lên **100.00% (báo cáo xuất)** (`+16.66 pp`), chủ động chặn và xử lý **37 trích dẫn link chết**, **4 mã `REF_X` ảo giác** và **17 câu luận điểm thiếu trích dẫn**. Khi tắt Guard (`no_citation_guard`), trích dẫn hợp lệ tụt xuống **93.33%** (lọt 2 thẻ `REF_X` ảo và 7 câu không trích dẫn ra báo cáo cuối, đồng thời bỏ qua kiểm tra link chết).
3. **HITL (`interrupt()` nút riêng theo Quy tắc 2):** So sánh `full` (chạy qua 3 chốt `interrupt` auto-approve) với `no_hitl` cho thấy **chi phí kiến trúc của 3 chốt HITL gần như bằng 0** (`+3.4s` độ trễ, `+\$0.0012`/phiên, không gọi lặp LLM khi resume), trong khi ở chế độ dùng thực tế, chốt HITL 2 cho phép người dùng loại nhanh nguồn nhiễu Tier-3 để nâng trực tiếp `SRR`.

---

## 5. Phân tích Lỗi & Tác động Tinh chỉnh Vòng xoắn ốc (`W6-5`: `v1` → `v2`)

So sánh công bằng giữa bản `v1` (10 lượt) và bản đóng băng `v2` (30 lượt) dưới **cùng bộ Judge `v2` đã hiệu chỉnh**:

| Chỉ số | Bản `v1` (10 runs) | Bản `v2` đóng băng (30 runs) | Thay đổi (`v1 → v2`) |
| :--- | :---: | :---: | :---: |
| **Faithfulness (Claude Judge `v2`)** | `77.43% ± 7.19%` | **78.91% ± 11.87%** | **+1.48 pp** *(TC02: +9.1 pp, TC03: +14.7 pp)* |
| **SRR (tổng / loại trừ TC10)** | `55.47%` / `61.63%` | **55.79%** / **60.85%** | **+0.32 pp** *(TC07 PDF: `27.3% → 73.9%`, **+46.6 pp**)* |
| **Coherence (1–5)** | `3.65 ± 0.31` | **3.84 ± 0.37** | **+0.19** |
| **Completeness (1–5)** | `2.68 ± 0.62` | **3.17 ± 0.64** | **+0.49** |
| **Citation Validity** | `100.00%` | **100.00%** | **0.00 pp (duy trì 100%)** |
| **Chi phí TB / phiên (USD)** | `\$0.0334` | **\$0.0359** | `+\$0.0025` *(vẫn < 36% ngân sách \$0.10)* |

**Các thay đổi đã triển khai & đóng băng trong `v2`:**
1. `planner_v2.py` + `planner.py`: rút ngắn câu hỏi tìm kiếm thành 5–10 từ khóa neo thực thể chính và **đọc trước 1,200 ký tự đầu của PDF đính kèm** → giúp `TC07` nhảy SRR từ **27.3% → 73.9% (+46.6 pp)**.
2. `reflector_v2.py`: buộc query lấp lỗ hổng vòng 2–3 giữ đúng thực thể chủ đề, tránh trôi sang bài ngoài miền.
3. `searcher.py`: fallback sang Tavily (`paper arxiv`, tối đa 2 lần/vòng) khi Semantic Scholar Free Pool trả `429` hoặc `0` kết quả.
4. `synthesizer_v2.py` + `synthesizer.py`: cấm chèn kiến thức nền ngoài `RETRIEVED FINDINGS`, **chỉ đưa vào `SOURCES CATALOGUE` các nguồn thực sự nằm trong `grounded_findings`** và gắn thẳng thẻ `[^REF_X]` sau từng claim/evidence để giảm gán nhầm nguồn.
5. **Hạ tầng tối ưu chi phí/quota:** thêm `read_url` SQLite cache, `embedding_service` SQLite SHA-256 cache và tinh chỉnh `chunk_size=2400, max_chunks=6` giúp hoàn tất 45 lượt chạy thực nghiệm thật (30 benchmark + 15 ablation) với **0 lỗi fail**.

**Giới hạn còn lại (ghi trung thực vào báo cáo bảo vệ — `W6-6`):**
- **Faithfulness (`78.91%` vs mục tiêu `95%`):** Dưới bộ Judge `v2` cực khắt khe (chấm `0` cả các câu đúng sự thật nhưng ghép thiếu 1 thẻ `[^REF_X]` hoặc làm tròn/diễn đạt lại hơi rộng từ nguồn), mô hình nhẹ `gemini-2.5-flash` vẫn đôi lúc gộp 2 nguồn chỉ gắn 1 thẻ hoặc đưa thêm chi tiết tóm tắt vào câu chuyển đoạn. Hướng khắc phục: nâng model Synthesizer lên phân khúc mạnh hơn (`gemini-2.5-pro` / `claude-sonnet`) hoặc thêm bước kiểm chứng NLI câu–chunk tự động.
- **SRR tự động (`60.85%` ngoài TC10 vs mục tiêu `85%`):** Khi không có `SEMANTIC_SCHOLAR_API_KEY` riêng, pool miễn phí trả `429` khá thường xuyên và kết quả tìm học thuật không có người lọc ở HITL 2 chứa nhiều bài lân cận (`TC02`, `TC05`). Trong luồng sử dụng thực tế có HITL 2, người dùng chọn lọc trực tiếp các nguồn Tier 1–2 trước khi Reader đọc sâu.
