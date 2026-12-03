**BÁO CÁO TIẾN ĐỘ ĐỊNH KỲ**

**HỌC PHẦN PROJECT 3**

```
Thông tin về sinh viên:
Họ và tên SV: 	Nguyễn Đình Hoàng		Mã sinh viên: 20235086
Họ và tên SV:           Lục Anh Tuấn                                Mã sinh viên: 20235237
Lớp:					Hệ đào tạo: Cử nhân
```

# Báo cáo tiến độ tuần 7

| **STT** | **Thời gian thực hiện** | **Công việc dự kiến thực hiện (theo đề cương)** | **Công việc đã thực hiện (liệt kê)** | **Mức độ hoàn thành công việc so với dự kiến** | **Các vấn đề còn tồn tại** |
| :---: | :---: | --- | --- | :---: | --- |
| 1. | **Tuần 7** *(Hoàn thiện Kiểm thử E2E Playwright, CI & Sửa lỗi Frontend — W5-8)* | - Đóng gói bộ test tự động Playwright E2E chạy với backend dùng LLM giả (luồng thành công, hủy phiên, viết lại HITL 3).<br>- Tích hợp job kiểm thử E2E vào GitHub Actions CI.<br>- Chuẩn hóa tài liệu kịch bản UAT thủ công. | - Bổ sung `backend/requirements-e2e.txt` và dựng trọn bộ 4 kịch bản Playwright E2E (`backend/tests/e2e/test_research_e2e.py`) trên Chromium headless cùng `scripts/run_demo_backend.py` (không cần Docker hay API key): 4/4 PASSED.<br>- Phát hiện và khắc phục 2 lỗi thực tế ở frontend (`useResearchWebSocket.ts`, `ResearchProgress.tsx`): race condition `clearInterrupt()` xóa nhầm modal HITL kế tiếp khi WebSocket trả về nhanh, và rò rỉ kết nối WebSocket lặp dưới React StrictMode.<br>- Thêm job `e2e-playwright` vào `.github/workflows/ci.yml` và hoàn thiện tài liệu kịch bản UAT thủ công `docs/uat_checklist.md`. | **100%** | Chờ push nhánh `main` để xác nhận CI xanh trực tiếp trên GitHub Actions. |
| 2. | **Tuần 7** *(Rà soát toàn diện mã nguồn & Khắc phục 9 lỗi kiến trúc Nhóm A/B/C trước Benchmark)* | - Kiểm tra tổng thể các mô-đun đã triển khai từ Tuần 3–6 đối chiếu với đặc tả `docs/spec/*` trước khi bước vào đánh giá thực nghiệm.<br>- Xử lý triệt để các lỗi tiềm ẩn về trích dẫn, ngân sách token, đọc tài liệu, Neo4j, Citation Guard và lưu trữ PostgreSQL.<br>- Chuẩn bị mô hình độc lập (Claude API) cho bước `LLM-as-a-Judge`. | - Sửa 9 lỗi thực tế chia thành 3 nhóm A, B, C (chi tiết bên dưới): đối soát `source_id` theo từng chunk ở Extractor (triệt tiêu `REF_UNKNOWN`), gắn `SessionBudget` cứng & cộng đủ `input_tokens`/`output_tokens`, chuẩn hóa đơn giá Gemini 2.5 Flash theo Spec 03, fallback abstract ở Reader & nối `priority_urls`, sửa `session_id`/`author_id`/`Concept` ở Neo4j KG Builder, tích hợp đầy đủ Citation Guard vào Synthesizer, nối `AsyncPostgresSaver` + `ResearchRepository` cho PostgreSQL & khôi phục sau restart server, sửa escape BibTeX và dọn SDK cũ.<br>- Bổ sung 11 unit test hồi quy (`test_audit_remediations.py`) — tổng **108/108 unit tests** + **4/4 E2E** PASS, Ruff & Mypy 0 lỗi trên **63 tệp nguồn**, Vite build PASS.<br>- Xác minh khóa Claude API trong `backend/.env` hoạt động ổn định (HTTP 200, 4,000 RPM) sẵn sàng cho `W6-2`. | **100%** | Điều chỉnh kế hoạch: dời giai đoạn chạy Benchmark thực nghiệm (`W6-1` → `W6-6`) sang **Tuần 8** để đảm bảo số liệu đo được chạy trên phiên bản đã sạch lỗi nền. |

## Công việc đã thực hiện:

##### **1. Hoàn thiện bộ kiểm thử tự động Playwright E2E, CI & Sửa lỗi Frontend (W5-8)**

- **Nâng cấp Demo Backend phục vụ E2E (`scripts/run_demo_backend.py`):**
  - Bổ sung tham số `--host`, `--port`, `--delay-scale` để chạy nhanh, cô lập cổng và không xung đột khi kiểm thử song song.
  - Cập nhật `DemoFakeLLM.generate_text` tự nhận diện khối `[HITL 3 REWRITE INSTRUCTIONS]` và phản hồi người dùng để sinh bản hiệu chỉnh (`Bản hiệu chỉnh #1`, `#2`) kèm trích dẫn hợp lệ cho kịch bản kiểm thử vòng viết lại.
- **Bộ kiểm thử trình duyệt Playwright tự động (`backend/tests/e2e/`):**
  - Thiết lập `conftest.py` tự động chọn cổng trống, khởi chạy song song `run_demo_backend.py` và Vite frontend, xử lý chính sách vòng lặp sự kiện `WindowsProactorEventLoopPolicy` cho driver Playwright trên Windows, đồng thời import `playwright` lười để lệnh chạy unit test CI không bị ảnh hưởng.
  - Triển khai **4 kịch bản E2E tự động** (`test_research_e2e.py`) chạy trên Chromium headless đạt **4/4 PASSED**:
    1. `test_e2e_happy_path_full_workflow`: kiểm tra validate đầu vào, tạo phiên, sửa kế hoạch ở HITL 1, bỏ chọn/chọn lại nguồn ở HITL 2, duyệt báo cáo ở HITL 3, kiểm tra Mục lục 5 phần, bấm mở Citation Popover `[REF_1]`, xác minh tải về thực tế 3 tệp `.md`, `.pdf` (`%PDF-`), `.bib` (`@article`/`@misc`) và kiểm tra màn hình Đồ thị tri thức (canvas, lọc loại nút, tìm kiếm).
    2. `test_e2e_cancel_flows_at_hitl1_and_hitl2`: hủy phiên tại HITL 1 và HITL 2, xác nhận trạng thái `CANCELLED` trên cả UI lẫn REST API.
    3. `test_e2e_rewrite_flow_and_max_limit`: kiểm tra validate phản hồi rỗng, chạy trọn 2 lượt viết lại HITL 3 (`1/2` → `2/2`), xác nhận nút `Yêu cầu viết lại` tự động bị vô hiệu hóa (`disabled`) khi chạm trần 2 lần, và kiểm tra nội dung hiệu chỉnh được giữ nguyên khi xuất bản.
    4. `test_e2e_reload_recovers_pending_hitl_state`: tải lại trình duyệt (`F5`) khi đang dừng ở HITL 1 vẫn khôi phục đầy đủ modal và trạng thái phiên.
- **Phát hiện và khắc phục 2 lỗi thực tế ở Frontend nhờ E2E:**
  - **Race condition `clearInterrupt()` (`ResearchProgress.tsx`, `useResearchWebSocket.ts`):** Trước đây `clearInterrupt()` xóa `pendingInterrupt` vô điều kiện sau `await api.resumeResearch(...)`; nếu WebSocket đẩy sự kiện `WAITING_SOURCE_CURATION` mới về nhanh hơn phản hồi HTTP của `/resume`, modal HITL 2 bị xóa nhầm khiến người dùng bị treo. Đã sửa bằng cách chỉ xóa khi đối tượng `pendingInterrupt` hiện tại khớp đúng tham chiếu đã gửi.
  - **Rò rỉ kết nối WebSocket dưới React StrictMode (`useResearchWebSocket.ts`):** Bổ sung cờ cục bộ `cancelled` và đối chiếu `wsRef.current === ws` trong các callback `onopen`/`onmessage`/`onclose` để chặn mở trùng kết nối WebSocket khi component mount/unmount.
- **Tích hợp CI & Kịch bản UAT thủ công:**
  - Cập nhật `.github/workflows/ci.yml` với 2 job độc lập: `backend-unit` (`ruff`, `mypy`, unit tests offline) và `e2e-playwright` (cài Chromium, build frontend, chạy `pytest -m e2e`).
  - Viết tài liệu kịch bản UAT thủ công `docs/uat_checklist.md` gồm 7 kịch bản (`UAT-01` → `UAT-07`).

![Kết quả bộ kiểm thử tự động Playwright E2E 4/4 PASSED](images_week7/01_playwright_e2e_results.png)

*Hình 1: Kết quả chạy thực tế 4/4 kịch bản kiểm thử tự động Playwright E2E trên Chromium headless.*

![Giao diện HITL 3 đạt giới hạn 2/2 lượt viết lại với Bản hiệu chỉnh #2](images_week7/02_hitl3_rewrite_limit_ui.png)

*Hình 2: Giao diện HITL 3 trong lượt kiểm thử E2E viết lại lần 2 (`Lượt viết lại: 2 / 2`), hiển thị `Bản hiệu chỉnh #2` theo phản hồi và tự động vô hiệu hóa nút Yêu cầu viết lại.*

![Giao diện luồng hủy phiên HITL 2 chuyển trạng thái CANCELLED](images_week7/03_cancel_flow_ui.png)

*Hình 3: Giao diện luồng hủy phiên tại chốt HITL 2 — trạng thái chuyển `CANCELLED`, hiển thị banner xác nhận và đầy đủ nhật ký sự kiện WebSocket.*

##### **2. Khắc phục lỗi Nhóm A — Độ chính xác trích dẫn Extractor, `SessionBudget`, Đơn giá chi phí & Reader**

Qua rà soát toàn bộ mã nguồn trước giai đoạn chạy benchmark thực tế, nhóm phát hiện và sửa triệt để 4 lỗi lõi ở Nhóm A (vốn bị che khuất trong unit test cũ do mock từng bước độc lập):

- **Sửa lỗi mất `source_id` (`REF_UNKNOWN`) ở bước Extractor (`extractor.py`, `extract_findings.py`):**
  - Trước đây `extractor_node` gọi `extract_key_findings` mà không truyền danh sách nguồn, khiến mọi phát hiện khi chạy thật bị gán `["REF_UNKNOWN"]` và bị Citation Guard cắt sạch thẻ trích dẫn.
  - Đã nâng cấp `extract_key_findings` hỗ trợ đối soát trực tiếp `source_chunks`: kiểm tra từng câu trích `evidence` khớp vật lý trong chunk nào thì gắn tất định đúng `source_id` của chunk đó (`REF_1`, `REF_2`, ...), loại bỏ hoàn toàn phát hiện không đối soát được (Rule 1), đồng thời trả về đầy đủ `entities` cho đồ thị tri thức và cộng dồn `input_tokens`, `output_tokens`, `tokens_used` vào state.
- **Kích hoạt thực thi `SessionBudget` cứng trên toàn pipeline & chuẩn hóa chi phí (`budget.py`, `planner.py`, `extractor.py`, `reflector.py`, `synthesizer.py`, `run_research_cli.py`):**
  - Xây dựng `resolve_session_budget` lấy đối tượng `SessionBudget` chung từ `config["configurable"]["budget"]` (do `SessionRunner` và `run_research_cli.py` khởi tạo cho mỗi phiên) hoặc tự khôi phục từ state; tất cả 4 node gọi LLM đều kiểm tra trần trước khi gọi và chuyển phiên sang `FAILED` ngay khi có `BudgetExhaustedError` (không còn nuốt ngoại lệ ở Extractor/Reflector).
  - Bổ sung hàm `estimate_gemini_cost_usd` tách riêng `input_tokens` và `output_tokens` theo đúng đơn giá tham chiếu Gemini 2.5 Flash trong Spec 03 (`$0.30 / 1M` input và `$2.50 / 1M` output) thay cho công thức ước tính phẳng `$0.15 / 1M` cũ.
- **Nâng cấp `reader_node` chống mất nguồn học thuật, chống lặp dữ liệu & hỗ trợ `priority_urls` (`reader.py`, `state.py`, `research.py`):**
  - Khi `read_url` gặp trang báo học thuật (IEEE/ACM/Springer) trả `403`/paywall/rỗng, `reader_node` tự động fallback sang `source.content_snippet` (abstract từ Semantic Scholar) để vẫn lập chỉ mục vào Qdrant, tránh rơi nguồn Tier 1.
  - Bổ sung cơ chế bỏ qua nguồn/URL/PDF đã nạp ở các vòng lặp trước cùng 3 reducer khử trùng trong `DeepResearchState` (`_merge_unique_documents`, `_merge_unique_findings`, `_merge_unique_entities`).
  - Nối tham số `request.urls` từ `POST /api/v1/research/start` vào `priority_urls` để `reader_node` đọc (có kiểm tra chống SSRF) và gắn mã `REF_URL_X`.

##### **3. Khắc phục lỗi Nhóm B — Hoàn thiện Neo4j KG Builder & Citation Guard đầy đủ**

- **Sửa lỗi `session_id` và `Concept` trong Neo4j (`kg_builder.py`, `neo4j_service.py`):**
  - Chuyển `kg_builder_node` sang gọi trực tiếp `merge_source_node`, `merge_author_and_link` (truyền đủ `session_id` và `author_id` từ Semantic Scholar) và `link_finding_to_source(..., session_id=session_id)` — khắc phục lỗi thiếu `session_id` khiến các cạnh `AUTHORED` và `EXTRACTED_FROM` không nối được trên Neo4j thật.
  - Bổ sung ghi nút `Concept` và cạnh `DISCUSSES` từ tập `entities` do Extractor bóc tách.
  - Lọc bỏ các liên kết rỗng (`source: None` sinh ra bởi `OPTIONAL MATCH` khi có nút cô lập) trong `neo4j_service.get_session_graph`.
- **Tích hợp đầy đủ Citation Guard trong `synthesizer_node` (`synthesizer.py`, `citation_guard.py`, `config.py`):**
  - Trước khi tổng hợp, đối soát bằng chứng của từng finding với tập tài liệu đã đọc (`verify_evidence_in_documents`) và lọc bỏ finding không có căn cứ.
  - Sau khi sinh bản nháp, tự động kiểm tra câu khẳng định thiếu nguồn trích dẫn: thực hiện tối đa 1 lượt sửa (repair) trong giới hạn ngân sách; nếu vẫn còn câu vi phạm thì cắt bỏ tất định theo đúng nguyên tắc **No Citation, No Claim** (`prune_uncited_claim_sentences` — chỉ cắt đúng phạm vi câu vi phạm, không ảnh hưởng câu hợp lệ cùng đoạn).
  - Tích hợp kiểm tra link/DOI sống cho các nguồn được trích dẫn (`enable_live_citation_link_check`, mặc định bật khi chạy thật và tự tắt trong unit test/demo offline), gỡ thẻ trích dẫn có link chết và lưu báo cáo kiểm định `citation_audit` (kèm `citation_validity_rate`) vào state.

##### **4. Khắc phục lỗi Nhóm C — Lưu trữ PostgreSQL `AsyncPostgresSaver`, Repository & Vệ sinh mã nguồn**

- **Lớp lưu trữ PostgreSQL & khôi phục sau khi restart (`backend/app/db/repository.py`, `main.py`, `session_runner.py`):**
  - Xây dựng `ResearchRepository` lưu trữ và truy vấn 3 bảng chính theo Spec 02: `research_sessions`, `sources` (cập nhật cả cờ `approved` sau HITL 2) và `final_reports` (lưu nội dung Markdown, `citations_json`, `evaluation_scores` gồm `input_tokens`, `output_tokens`, `estimated_cost_usd`, `citation_audit`).
  - Nối `AsyncPostgresSaver.from_conn_string(...)` trong `lifespan` của `app/main.py` thay cho `MemorySaver` mặc định.
  - Cập nhật `ResearchSessionRunner` hỗ trợ tự khôi phục phiên và báo cáo từ PostgreSQL + checkpoint (`aget_status`, `aget_report_data`) ngay cả sau khi khởi động lại server; đồng thời đảm bảo ghi xong DB trước khi chuyển trạng thái terminal (`COMPLETED`/`FAILED`/`CANCELLED`) để tránh race condition đọc sớm.
- **Vệ sinh mã nguồn:**
  - Sửa `_escape_bibtex_text` trong `export_service.py` sang regex một lượt để không escape trùng dấu ngoặc `{}` của `\textbackslash{}`.
  - Gỡ bỏ 2 gói SDK Gemini cũ (`google-generativeai`, `langchain-google-genai`) khỏi `backend/requirements.txt` đúng theo quyết định Q8.
  - Kiểm tra và chuẩn hóa cú pháp `CLAUDE_API_KEY=` trong `backend/.env`, xác nhận khóa hoạt động (HTTP 200, 4,000 RPM) phục vụ vai trò mô hình Judge độc lập ở `W6-2`.

##### **5. Kiểm thử hồi quy & Cổng chất lượng Tuần 7**

- Xây dựng bộ **11 unit test hồi quy mới** trong `backend/tests/unit/test_audit_remediations.py` (chạy 100% offline không cần mạng hay Docker) bao phủ đầy đủ cả 9 lỗi Nhóm A, B, C, bao gồm cả bài test mô phỏng restart server khôi phục phiên từ SQLite/SQLAlchemy và checkpointer.
- **Kết quả kiểm thử & Cổng chất lượng tổng thể:**
  - **Unit & Regression Tests (`pytest -m "not integration and not e2e"`):** **108/108 PASSED** (tăng từ 97 lên 108 bài test; xóa bỏ toàn bộ cảnh báo `UserWarning` của LangGraph).
  - **Playwright Browser E2E (`pytest -m e2e -v`):** **4/4 PASSED** trên Chromium headless.
  - **Ruff Linter & Mypy Type Check:** **0 lỗi** trên toàn bộ **63 tệp nguồn** (`backend/app` + `scripts`).
  - **Frontend Production Build (`tsc -b && vite build`):** **PASSED** (0 lỗi TypeScript, build trong 557ms).

![Kết quả 11/11 unit test hồi quy cho 9 lỗi kiến trúc Nhóm A/B/C](images_week7/04_audit_remediations_tests.png)

*Hình 4: Kết quả 11/11 bài kiểm thử hồi quy `test_audit_remediations.py` xác minh toàn bộ các bản sửa lỗi Nhóm A, B, C.*

![Tổng hợp cổng chất lượng Tuần 7: Ruff, Mypy 63 tệp, 108 Unit Tests, Vite Build](images_week7/05_quality_gates_week7.png)

*Hình 5: Cổng chất lượng Tuần 7 — Ruff & Mypy 0 lỗi trên 63 tệp nguồn, 108/108 unit tests PASS và Frontend production build PASS.*

---

#### **CÔNG VIỆC CÒN TỒN ĐỌNG**

- **Chức năng mở rộng Google OAuth2 & Phản hồi nguồn cá nhân hóa (W5-6 — UC-10, UC-13):** Tiếp tục tạm gác theo phân loại ưu tiên trong `docs/plan.md` (*"mở rộng, làm nếu đủ thời gian"*) để tập trung cho giai đoạn Đánh giá thực nghiệm (Tuần 8).
- **Xác nhận CI trực tiếp trên GitHub Actions:** Cần đẩy (`git push`) các bản sửa lỗi và workflow `.github/workflows/ci.yml` mới lên nhánh `main` để xác nhận cả 2 job `backend-unit` và `e2e-playwright` chạy xanh trên hạ tầng GitHub.

---

#### **MỤC TIÊU TIẾP THEO (TUẦN 8: ĐÁNH GIÁ THỰC NGHIỆM & BENCHMARK — W6-1 ĐẾN W6-6)**

- **Chạy bộ Benchmark 10 Test Cases (W6-1):** Xây dựng script benchmark có lưu trung gian (resume được khi chạm hạn mức API), chạy đủ 10 đề tài chuẩn (`TC01`–`TC10`) × 3 lần để đo phương sai; ghi nhận SRR, Faithfulness, Citation Validity (từ `citation_audit`), ANL, thời gian, `input_tokens`/`output_tokens` và chi phí thực tế vào `benchmark_results.json`.
- **LLM-as-a-Judge độc lập & Hiệu chỉnh nhãn tay (W6-2):** Sử dụng khóa **Claude API** độc lập (khác Gemini, đã xác minh hoạt động ở Tuần 7) để chấm Faithfulness, trích xuất bảng 20–30 luận điểm để gán nhãn thủ công đối chiếu và báo cáo tỷ lệ đồng thuận.
- **So sánh Baseline Đồ án 2 (W6-3):** Chạy lại hệ thống baseline Đồ án 2 trên cùng bộ 10 TC và cùng thước đo để lập bảng so sánh công bằng.
- **Thí nghiệm Ablation (W6-4):** Thực nghiệm lược bỏ từng thành phần (không Reflector, không Citation Guard, không HITL) để định lượng đóng góp của từng mô-đun.
- **Phân tích lỗi, tinh chỉnh prompt & đối chiếu NFR (W6-5, W6-6):** Đóng băng phiên bản prompt tối ưu và cập nhật toàn bộ số liệu đo thực tế (3–5 phút, <= $0.10/phiên, <= 150k token) vào báo cáo cuối kỳ trước khi sang giai đoạn Đóng gói & Bảo vệ (`W7-1`..`W7-6`).
