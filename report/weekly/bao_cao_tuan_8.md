**BÁO CÁO TIẾN ĐỘ ĐỊNH KỲ**

**HỌC PHẦN PROJECT 3**

```
Thông tin về sinh viên:
Họ và tên SV: 	Nguyễn Đình Hoàng		Mã sinh viên: 20235086
Họ và tên SV:           Lục Anh Tuấn                                Mã sinh viên: 20235237
Lớp:					Hệ đào tạo: Cử nhân
```

# Báo cáo tiến độ tuần 8

| **STT** | **Thời gian thực hiện** | **Công việc dự kiến thực hiện (theo đề cương)** | **Công việc đã thực hiện (liệt kê)** | **Mức độ hoàn thành công việc so với dự kiến** | **Các vấn đề còn tồn tại** |
| :---: | :---: | --- | --- | :---: | --- |
| 1. | **Tuần 8** *(Xây dựng & chạy bộ Benchmark 10 TC × 3 lượt — W6-1)* | - Dựng bộ chạy thực nghiệm tự động cho 10 đề tài chuẩn `TC01`–`TC10` (mỗi TC 3 lần đo phương sai), có cơ chế checkpoint/resume tránh mất tiến độ khi chạm quota API.<br>- Tạo 2 tệp PDF chuẩn cho `TC07` (bản nháp RAG) và `TC09` (datasheet bảng phần cứng).<br>- Lưu golden runs cho `TC01`, `TC02`, `TC10` phục vụ demo offline (`W7-4`). | - Triển khai trọn bộ gói `backend/app/evaluation/{test_cases,metrics,runner}.py` cùng 3 CLI `scripts/{run_benchmark,generate_benchmark_pdfs,analyze_benchmark}.py`.<br>- Tạo 2 tệp PDF chuẩn `tc07_rag_draft.pdf` (*AHG-RAG*) và `tc09_hardware_datasheet.pdf` (*NovaCore X200*, 3 bảng số liệu chuẩn) đã xác minh trích bảng Markdown nguyên vẹn bằng `parse_pdf`.<br>- Bổ sung SQLite cache cho `read_url` và `embedding_service` (hash SHA-256) cùng `chunk_size=2400, max_chunks=6` giúp hoàn tất trọn **30/30 lượt chạy thật (`0` lỗi fail)** vào `evaluation/benchmark_results.json` và lưu đủ 3 golden runs (`TC01`, `TC02`, `TC10`). | **100%** | `W6-3` (so sánh lại baseline Đồ án 2) được thống nhất bỏ qua để tập trung nguồn lực cho Ablation, tối ưu vòng xoắn ốc và hiệu chỉnh Judge. |
| 2. | **Tuần 8** *(LLM-as-a-Judge độc lập bằng Claude & Hiệu chỉnh 30 nhãn tay — W6-2)* | - Dựng bộ chấm chéo `LLM-as-a-Judge` dùng mô hình độc lập khác Gemini.<br>- Xuất 20–30 luận điểm mù để sinh viên tự gán nhãn tay đối chiếu và tính tỷ lệ đồng thuận / Cohen's Kappa. | - Xây dựng `backend/app/evaluation/judge.py` và `scripts/calibrate_judge.py` dùng **Claude Sonnet (`claude-sonnet-5-5`)** chấm chéo cho Agent **Gemini 2.5 Flash** (tách biệt hoàn toàn họ mô hình, chống *self-preference bias*).<br>- Xuất **30 luận điểm phân tầng ẩn nhãn** (`manual_labeling_claims.csv` + `judge_blind_key.json`) và gán nhãn tay đủ `30/30`: **Raw Agreement = 73.33%**, **Cohen's Kappa κ = 0.4872**, **Judge Recall = 91.67%** (`TP=11, FP=7, FN=1, TN=11`).<br>- Từ phân tích 8 ca bất đồng, siết chặt prompt thành **Judge v2** (bắt lỗi mở rộng phạm vi & gán nhầm `[^REF_X]`) rồi chấm lại đồng nhất cho cả `v1`, `v2` (30 runs) và Ablation. | **100%** | Tỷ lệ đồng thuận ở mức trung bình khá (`κ = 0.4872`) do 5/8 ca bất đồng bắt nguồn từ cửa sổ trích xuất CSV ngắn hơn ngữ cảnh đầy đủ của Judge (đã nâng cấp bộ xếp hạng finding theo độ trùng từ khóa). |
| 3. | **Tuần 8** *(Ablation, Tinh chỉnh vòng xoắn ốc v1 → v2 & Đo NFR thực tế — W6-4, W6-5, W6-6)* | - Chạy thí nghiệm lược bỏ từng thành phần (`no_reflector`, `no_citation_guard`, `no_hitl`).<br>- Phân tích lỗi Pass 1, tinh chỉnh & đóng băng phiên bản prompt `v2`.<br>- Đối chiếu số liệu thực đo với mục tiêu NFR trong Spec 00 và ghi nhận trung thực giới hạn. | - Thực hiện vòng xoắn ốc `W6-5`: triển khai `planner_v2.py` (query ngắn 5–10 từ khóa neo thực thể + đọc preview 1,200 ký tự đầu của PDF), `reflector_v2.py`, fallback Tavily khi Semantic Scholar 429, `synthesizer_v2.py` + khóa `SOURCES CATALOGUE` theo `grounded_findings`. Đóng băng `v2`: SRR `TC07` nhảy **`36.4% → 73.9%` (+37.5 pp)**, Coherence `+0.19`, Completeness `+0.49`, Faithfulness `+1.48 pp`.<br>- Chạy đủ **15/15 lượt Ablation** (`5 TC × 3 cấu hình`): chứng minh Reflector đóng góp `+35.5%` Coverage & `+8.53 pp` Faithfulness; Citation Guard nâng validity trên 30 runs từ `83.34% → 100.0%` (chặn 37 link chết, 4 thẻ ảo, 17 câu thiếu nguồn); HITL 3 chốt chỉ thêm `+3.4s` / `+\$0.0012`.<br>- Tổng hợp báo cáo `evaluation/W6_EVALUATION_REPORT.md`, cập nhật `docs/plan.md`, `docs/HANDOFF.md`, bổ sung 8 unit test mới (**120/120 unit tests PASS**, Ruff & Mypy 0 lỗi trên 75 tệp) và đẩy lên GitHub (`95ef065`). | **100%** | Faithfulness (`78.91%` dưới Judge v2 khắt khe) và SRR tự động không HITL 2 (`60.85%` ngoài TC10) chưa đạt mục tiêu lý tưởng `95%` / `85%`; đã ghi nhận trung thực nguyên nhân gốc và giải pháp vào báo cáo theo đúng `W6-6`. |

## Công việc đã thực hiện:

##### **1. Hạ tầng Benchmark 10 TC × 3 Lượt & Kết quả Chính thức (W6-1)**

- **Thiết kế bộ kiểm thử chuẩn & PDF đầu vào (`backend/app/evaluation/test_cases.py`, `scripts/generate_benchmark_pdfs.py`):**
  - Chuẩn hóa đủ 10 kịch bản `TC01`–`TC10` theo đúng bảng benchmark trong `docs/spec/00_overview.md`, bao phủ song ngữ Việt–Anh, đa nguồn học thuật/web, trích bảng PDF và trường hợp adversarial cạn nguồn (`TC10`).
  - Khởi tạo 2 tệp PDF chuẩn bằng PyMuPDF Story và xác minh bằng `parse_pdf` (không lỗi font/vỡ bảng): `backend/tests/fixtures/tc07_rag_draft.pdf` (*Adaptive Hybrid-Graph RAG*, 2 trang, 1 bảng thực nghiệm) cho `TC07` và `backend/tests/fixtures/tc09_hardware_datasheet.pdf` (*NovaCore X200 AI Accelerator*, 2 trang, 3 bảng số liệu FP8/BF16/HBM3e/Inference/Training) cho `TC09`.
  - Đồng thời khắc phục 1 lỗi tiềm ẩn trong `reader.py` để tệp PDF người dùng tải lên luôn được ưu tiên nạp, không bị cắt bởi giới hạn mềm `max_documents_to_read`.
- **Cơ chế chạy bền bỉ & tối ưu quota (`runner.py`, `cache.py`, `read_url.py`, `embedding_service.py`):**
  - Xây dựng runner `scripts/run_benchmark.py` ghi checkpoint nguyên tử sau từng lượt chạy vào `evaluation/benchmark_results.json`, cho phép tạm dừng và `resume` an toàn mà không mất dữ liệu hay phải gọi lại API đã xong.
  - Bổ sung **SQLite Page Cache** trong `read_url.py` (kiểm tra SSRF luôn chạy trước cache) và **SQLite Embedding Cache theo hash SHA-256** trong `embedding_service.py` kết hợp `chunk_size=2400, max_chunks=6` giúp giảm gần 3× lượt gọi `gemini-embedding-001`, hoàn tất trọn **30/30 lượt chính thức (`0` lỗi fail)** và lưu đủ **3 golden runs** (`tc01_golden.json`, `tc02_golden.json`, `tc10_golden.json`) tại `backend/tests/fixtures/golden_runs/`.
- **Kết quả chính thức trên 30 lượt (Agent `gemini-2.5-flash` vs Judge `claude-sonnet-5-5`):**
  - **Citation Validity (hậu Guardrail):** **`100.00% ± 0.00%`** trên cả 30/30 lượt.
  - **TC10 Zero-Data Refusal Accuracy:** **`100.00%`** (3/3 lượt Agent đều thẳng thắn thừa nhận chưa có công trình kết hợp Mamba & Quantum Gravity, không bịa đặt paper).
  - **ANL (Số vòng lặp TB):** **`2.10 ± 0.55`** (nằm đúng giữa vùng tối ưu `1.8–2.5`).
  - **Faithfulness (Judge v2):** **`78.91% ± 11.87%`** (`p50 = 79.5%`, `p95 = 94.6%`; nổi bật `TC03 = 89.7%`, `TC04 = 87.5%`, `TC02 = 84.1%`, `TC05 = 81.4%`, `TC08 = 81.3%`).
  - **SRR (Source Relevance Rate):** **`55.79%`** trên cả 10 TC (**`60.85% ± 20.21%`** khi loại trừ TC10 cạn nguồn; `TC08 = 76.8%`, `TC07 = 73.9% ± 2.0%`, `TC06 = 73.2%`, `TC01 = 71.3%`).
  - **Coherence (thang 1–5):** **`3.84 ± 0.37`** (`p50 = 3.90`, `p95 = 4.41`; 4 TC đạt `>= 4.0`: `TC09 = 4.27`, `TC10 = 4.17`, `TC04 = 4.00`, `TC05 = 4.00`).

![Biểu đồ kết quả Benchmark W6-1 trên 10 Test Cases x 3 lượt](images_week8/01_benchmark_30runs_per_tc.png)

*Hình 1: Kết quả thực nghiệm chính thức `W6-1` trên 10 Test Cases × 3 lượt (`n = 30 runs`, `0` lỗi fail) hiển thị Faithfulness, SRR (`mean ± std`) và Citation Validity (`100%`) cùng các chỉ số KPI tổng quan.*

##### **2. LLM-as-a-Judge độc lập bằng Claude & Hiệu chỉnh 30 Nhãn tay Mù (W6-2)**

- **Kiến trúc chấm chéo độc lập (`backend/app/evaluation/judge.py`):**
  - Toàn bộ báo cáo sinh bởi **Gemini 2.5 Flash** được chấm độc lập bởi **Claude Sonnet (`claude-sonnet-5-5`)** qua `get_judge_llm_service()` với 3 schema có cấu trúc: (1) bóc tách và đối soát từng luận điểm nguyên tử (`Faithfulness`), (2) chấm nhị phân từng nguồn (`SRR`), và (3) chấm điểm `Coherence`, `Completeness`, `Plan Quality` kèm kiểm tra từ chối bịa đặt `proper_abstention` cho `TC10`.
  - Mở rộng bộ gom ngữ cảnh Judge lên `140,000` ký tự và ưu tiên đặt toàn bộ `VERIFIED EXTRACTED FINDINGS` cùng các tài liệu được trích dẫn lên đầu, loại bỏ hoàn toàn hiện tượng cắt mất dẫn chứng vòng 2–3 từng xuất hiện trong Pass 1 sơ bộ.
- **Quy trình hiệu chỉnh mù bằng 30 nhãn tay (`scripts/calibrate_judge.py`):**
  - Lấy mẫu phân tầng **30 luận điểm** xuất ra `evaluation/calibration/manual_labeling_claims.csv` (ẩn nhãn Judge vào file riêng `judge_blind_key.json`) kèm tài liệu đọc song song `manual_labeling_guide.md`.
  - Sau khi sinh viên gán nhãn tay hoàn tất `30/30` câu, kết quả đối chiếu tại `evaluation/calibration/calibration_report.json` ghi nhận: **Raw Agreement = 73.33% (`22/30`)**, **Cohen's Kappa κ = 0.4872**, **Judge Recall = 91.67%**, **Precision = 61.11%**, **F1 = 73.33%** (`TP = 11`, `FP = 7`, `FN = 1`, `TN = 11`).
  - Phân tích chi tiết 8 ca bất đồng chỉ ra **5/8 ca** do đoạn trích CSV ngắn (`1,600` ký tự đầu) che mất finding cụ thể, **1/8 ca** là ca borderline, và **2/8 ca** (`CLM_14`, `CLM_24`) do Judge `v1` hơi lỏng tay với lỗi mở rộng phạm vi và gán thiếu thẻ nguồn ghép. Từ đó, nhóm đã hiệu chỉnh thành **Judge v2** siết chặt quy tắc đối soát thẻ nguồn & phạm vi, nâng cấp xếp hạng ngữ cảnh theo độ trùng từ khóa và chấm lại đồng nhất cho toàn bộ thí nghiệm.

![Kết quả hiệu chỉnh W6-2 giữa 30 nhãn tay mù và Claude Sonnet Judge](images_week8/02_w62_calibration_confusion.png)

*Hình 2: Ma trận nhầm lẫn (Confusion Matrix) và các chỉ số đồng thuận (`Raw Agreement = 73.33%`, `κ = 0.4872`, `Recall = 91.67%`) khi hiệu chỉnh Claude Sonnet Judge trên 30 luận điểm gán nhãn tay mù (`W6-2`).*

##### **3. Thí nghiệm Ablation — Định lượng Đóng góp từng Thành phần (W6-4)**

Để chứng minh giá trị của từng mô-đun kiến trúc, nhóm chạy 3 cấu hình rút gọn (`no_reflector`, `no_citation_guard`, `no_hitl`) trên cùng tập **5 Test Cases phân tầng đại diện** (`TC01` Web EN, `TC03` Học thuật EN, `TC05` Deep 3 vòng PINNs, `TC07` PDF+SOTA VI, `TC10` Adversarial 0-Data — tổng **15/15 lượt thành công**) và so sánh công bằng với tập con 5 TC tương ứng của cấu hình `full` (`15 runs`):

- **Đóng góp của Reflector (`no_reflector` với `max_loops=1`):** Khi tắt vòng phản tư lấp lỗ hổng, `Coverage Score` sụt mạnh **-35.5%** (`0.614 → 0.396`), `Completeness` giảm **-0.67 điểm** (`3.23 → 2.56`), và `Faithfulness` tụt **-8.53 pp** (`78.59% → 70.06%`) do thiếu dữ liệu buộc bước tổng hợp dễ suy diễn hơn. Chi phí đánh đổi của vòng phản tư chỉ thêm ~53 giây và `\$0.0155`/phiên.
- **Đóng góp của Citation Guard (`no_citation_guard` & thống kê 30 runs `full`):** Trên toàn bộ 30 lượt chạy `full`, Citation Guard nâng `Citation Validity` từ **83.34%** (bản nháp thô trước guard) lên **100.00%** (báo cáo xuất), chủ động chặn và xử lý **37 trích dẫn link chết**, **4 mã `REF_X` ảo giác** và **17 câu khẳng định thiếu trích dẫn**. Khi tắt Guard, `Citation Validity` rơi xuống **93.33%** và làm lọt thẻ ảo cùng 7 câu không nguồn vào báo cáo cuối.
- **Chi phí kiến trúc của 3 chốt HITL (`no_hitl` vs `full`):** Chạy qua 3 chốt `interrupt()` độc lập (Quy tắc 2) chỉ phát sinh độ trễ phụ trợ **`+3.4s`** (`136.3s → 139.7s`) và **`+\$0.0012`**/phiên, xác nhận không gọi lặp LLM khi resume, trong khi ở chế độ dùng thực tế chốt HITL 2 giúp người dùng lọc trực tiếp nguồn nhiễu Tier-3 để cải thiện SRR.

![Biểu đồ so sánh thí nghiệm Ablation W6-4 trên 4 cấu hình](images_week8/03_w64_ablation_comparison.png)

*Hình 3: So sánh định lượng thí nghiệm Ablation (`W6-4`) giữa `full (v2)`, `no_reflector`, `no_citation_guard` và `no_hitl` trên cùng 5 TC phân tầng (`TC01, TC03, TC05, TC07, TC10`).*

##### **4. Tinh chỉnh Vòng xoắn ốc (`v1` → `v2`) & Đối chiếu NFR Thực tế (W6-5, W6-6)**

- **Vòng xoắn ốc `W6-5` (`v1` → `v2` đóng băng, đo trên cùng Judge `v2`):**
  - Từ phân tích lỗi Pass 1 (`evaluation/benchmark_results_v1.json`), nhóm tạo bộ prompt có phiên bản `v2` (`planner_v2.py`, `reflector_v2.py`, `synthesizer_v2.py`) và 3 cải tiến lõi: (1) rút ngắn truy vấn tìm kiếm thành 5–10 từ khóa neo thực thể chính + đọc trước 1,200 ký tự đầu của tệp PDF đính kèm (`TC07`, `TC09`); (2) tự động fallback sang Tavily (`paper arxiv`, tối đa 2 lần/vòng) khi Semantic Scholar Free Pool trả `429` hoặc `0` kết quả; (3) chỉ đưa vào `SOURCES CATALOGUE` các nguồn thực sự nằm trong `grounded_findings` và gắn thẻ `[^REF_X]` sát từng claim/evidence để giảm gán nhầm nguồn.
  - **Tác động đo được:** SRR của `TC07` (PDF) tăng vọt từ **`36.4% → 73.9%` (+37.5 pp)**, `Completeness` tăng **`+0.49`** (`2.68 → 3.17`), `Coherence` tăng **`+0.19`** (`3.65 → 3.84`), và `Faithfulness` tăng **`+1.48 pp`** (`77.43% → 78.91%`, với `TC03` đạt `89.7%`, `TC04` đạt `87.5%`).
- **Đối chiếu NFR thực tế so với Mục tiêu Spec 00 (`W6-6` — Quy tắc 8 trung thực số liệu):**
  - **6/8 chỉ tiêu ĐẠT & VƯỢT mục tiêu:** Citation Validity **`100.0%`** (mục tiêu `100%`), TC10 Refusal **`100.0%`** (`3/3`), ANL **`2.10`** (mục tiêu `1.8–2.5`), Độ trễ TB **`138.7s`** (`p50 = 137.8s`, `p95 = 190.9s`, nhanh hơn mục tiêu `180–300s`), Token TB **`41,562`** (`p95 = 52,384` — chỉ dùng ~28% trần `150,000`), và Chi phí TB **`\$0.0359`** (`p95 = \$0.0465` — rẻ gần **2.8 lần** trần `\$0.10`).
  - **2 chỉ tiêu ghi nhận chưa đạt ngưỡng lý tưởng trong chế độ chạy hoàn toàn tự động:** `Faithfulness` (`78.91%`, p95 `94.6%` so với mục tiêu `>= 95%` dưới Judge v2 khắt khe kiểm cả gán đúng từng thẻ `[^REF_X]`) và `SRR` tự động không lọc HITL 2 (`60.85%` ngoài TC10 so với `>= 85%` do Semantic Scholar không có API key riêng hay trả 429). Nhóm đã ghi nhận trung thực số thực đo và phân tích hướng khắc phục trong `evaluation/W6_EVALUATION_REPORT.md`.

![So sánh v1 sang v2 và đối chiếu NFR thực tế với mục tiêu Spec 00](images_week8/04_w65_v1_vs_v2_and_nfr.png)

*Hình 4: Tác động tinh chỉnh vòng xoắn ốc `W6-5` (`v1 → v2` dưới cùng Judge `v2`) và biểu đồ đối chiếu 8 chỉ tiêu NFR thực đo (`n = 30 runs`) với mục tiêu `docs/spec/00_overview.md` (`W6-6`).*

##### **5. Kiểm thử hồi quy, Cổng chất lượng Tuần 8 & Lưu trữ GitHub**

- Bổ sung bộ **8 unit test mới** trong `backend/tests/unit/test_evaluation_w6.py` (chạy 100% offline không mạng) kiểm thử bộ 10 TC, trích bảng PDF `TC07`/`TC09`, tính toán Cohen's Kappa & SDI, vòng lặp chấm Judge + calibration CSV, checkpoint/resume & xuất golden run, cờ ablation `disable_citation_guard`, `planner_v2` đọc preview PDF, fallback Tavily khi Semantic Scholar 429 và SQLite Embedding Cache.
- **Kết quả cổng chất lượng sau khi đóng băng `v2`:**
  - **Ruff Linter (`ruff check . ..\scripts`):** **0 lỗi** (`All checks passed!`).
  - **Mypy Type Check (`mypy app ..\scripts`):** **0 lỗi** trên **75 tệp nguồn** (tăng từ 63 lên 75 tệp, 0 ngoại lệ nợ kỹ thuật).
  - **Unit Tests (`pytest -m "not integration and not e2e"`):** **120/120 PASSED** (tăng từ 112 lên 120 bài test).
- Cập nhật đầy đủ nhật ký tiến độ trong `docs/plan.md`, `docs/HANDOFF.md`, xuất báo cáo thực nghiệm hoàn chỉnh `evaluation/W6_EVALUATION_REPORT.md` và đẩy commit `95ef065` (42 tệp) lên nhánh `main` của GitHub.

![Cổng chất lượng Tuần 8: Ruff, Mypy 75 tệp, 120 Unit Tests và commit GitHub](images_week8/05_quality_gates_week8.png)

*Hình 5: Cổng chất lượng Tuần 8 — Ruff & Mypy 0 lỗi trên 75 tệp nguồn, 120/120 unit tests PASS, đủ 45/45 lượt thực nghiệm + 3 golden runs và đã đẩy commit `95ef065` lên `origin/main`.*

---

#### **CÔNG VIỆC CÒN TỒN ĐỌNG**

- **Chức năng mở rộng Google OAuth2 & Phản hồi nguồn cá nhân hóa (`W5-6` — UC-10, UC-13):** Giữ ở nhóm mở rộng (*future work*) theo `docs/plan.md`, sẽ ghi nhận rõ phạm vi trong tài liệu đồng bộ `W7-2`.
- **Nâng cấp chất lượng `Faithfulness` & `SRR` tự động trong hướng phát triển:** Đề xuất dùng khóa Semantic Scholar API riêng và mô hình mạnh hơn cho bước Synthesizer (`gemini-2.5-pro` / `claude-sonnet`) kết hợp bước lọc HITL 2 thực tế của người dùng.

---

#### **MỤC TIÊU TIẾP THEO (TUẦN 9: ĐÓNG GÓI & BẢO VỆ ĐỒ ÁN — W7-1 ĐẾN W7-6)**

- **Đóng gói sản xuất bằng Docker (`W7-1`):** Hoàn thiện `docker-compose.prod.yml`, `backend/Dockerfile`, `frontend/Dockerfile` (Nginx), tự chạy Alembic migration khi khởi động và kiểm tra `.env.example` chạy sạch bằng một lệnh trên máy mới.
- **Đồng bộ tài liệu & Sơ đồ (`W7-2`):** Cập nhật `README.md`, OpenAPI docs, đối chiếu toàn bộ `uml/` và báo cáo cuối kỳ khớp 100% với mã nguồn thực tế (`v2` prompts, đa nhà cung cấp Gemini/Claude, SQLite caches).
- **Rà soát bảo mật cuối (`W7-3`):** Quét bí mật toàn repo, kiểm tra phụ thuộc (`pip-audit`), xác nhận rate limit API và đảm bảo log không ghi lộ nội dung nhạy cảm.
- **Chế độ Demo dự phòng Offline (`W7-4`):** Tích hợp chế độ phát lại 3 golden runs thật đã ghi (`TC01`, `TC02`, `TC10`) vào backend demo để trình chiếu mượt mà ngay cả khi tắt mạng lúc bảo vệ.
- **Hoàn thiện nộp & Phát hành (`W7-5`, `W7-6`):** Đưa toàn bộ số liệu và 5 biểu đồ thực nghiệm Tuần 8 vào báo cáo cuối kỳ, slide thuyết trình, video demo, bộ câu hỏi phản biện và gắn tag phát hành `v1.0`.
