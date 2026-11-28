**BÁO CÁO TIẾN ĐỘ ĐỊNH KỲ**

**HỌC PHẦN PROJECT 3**

```
Thông tin về sinh viên:
Họ và tên SV: 	Nguyễn Đình Hoàng		Mã sinh viên: 20235086
Họ và tên SV:           Lục Anh Tuấn                                Mã sinh viên: 20235237
Lớp:					Hệ đào tạo: Cử nhân
```

# Báo cáo tiến độ tuần 6

| **STT** | **Thời gian thực hiện** | **Công việc dự kiến thực hiện (theo đề cương)** | **Công việc đã thực hiện (liệt kê)** | **Mức độ hoàn thành công việc so với dự kiến** | **Các vấn đề còn tồn tại** |
| :---: | :---: | --- | --- | :---: | --- |
| 1. | **Tuần 6** *(Tồn đọng API Key & Backend Web API / WebSocket — W5-1, W5-2, W5-7)* | - Hoàn thiện tích hợp Semantic Scholar API Key.<br>- Xây dựng REST API hoàn chỉnh (`/start`, `/resume`, `/cancel`, `/report`, `/export`, `/graph`) chạy LangGraph nền & quản lý phiên đồng thời.<br>- WebSocket Streaming v1 hỗ trợ bộ đệm & replay `last_event_id`.<br>- Upload PDF an toàn (MIME thật, <= 25 MB, chống path traversal). | - Đã nhận và cấu hình `SEMANTIC_SCHOLAR_API_KEY`, chỉnh `aiolimiter` dưới 1 req/s (`time_period=1.2s`); integration test live pass 2/2.<br>- Triển khai `session_runner.py` (chạy LangGraph nền, `resume` idempotent, xử lý lỗi 404/409/422) & bộ route `research.py`, `export.py`, `graph.py`.<br>- Sửa lỗi truyền PDF upload sau `/start` vào graph state tại `plan_approval` & `reader` (kèm test hồi quy).<br>- Xây dựng `WebSocketManager` v1 (bộ đệm 500 sự kiện, replay `?last_event_id=N`, heartbeat).<br>- Triển khai `upload_service.py` kiểm tra chữ ký `%PDF-`, MIME, <= 25 MB, lưu ngoài thư mục web. | **100%** | Không có |
| 2. | **Tuần 6** *(Frontend React, 3 Modal HITL, Xuất báo cáo & Đồ thị Tri thức — W5-3, W5-4, W5-5, UAT)* | - Hook `useResearchWebSocket`, máy trạng thái UI 13 trạng thái, thanh ngân sách token & 3 Modal HITL.<br>- Màn hình Báo cáo Markdown, popover trích dẫn `[^REF_X]`, xuất `.md`, `.pdf`, `.bib`.<br>- Trực quan hóa Đồ thị Tri thức Neo4j (UC-09), xử lý pluggable khi tắt Neo4j.<br>- Kiểm thử tự động & UAT trọn luồng trên trình duyệt. | - Hoàn thiện `useResearchWebSocket.ts` (auto-reconnect + replay `last_event_id`) và 4 màn hình React: `ResearchInput`, `ResearchProgress`, `ReportView`, `KnowledgeGraph`.<br>- Dựng đủ 3 modal HITL (sửa 3-5 câu hỏi phụ, chọn nguồn Tier 1-3, duyệt/viết lại báo cáo tối đa 2 lượt) + thanh ngân sách token.<br>- Màn hình Báo cáo có mục lục, thẻ `[REF_X]` mở Citation Popover, tải `.md`/`.pdf` (PyMuPDF Story hỗ trợ UTF-8) và `.bib` (`@article`/`@misc`).<br>- Đồ thị tri thức tương tác (lọc nút & cạnh an toàn, tìm kiếm, zoom, drawer chi tiết nút + quan hệ, báo pluggable khi `ENABLE_NEO4J=false`).<br>- 97/97 unit tests backend PASS, Ruff/Mypy 0 lỗi trên 62 tệp, `vite build` PASS (582ms), UAT trọn luồng trình duyệt qua `run_demo_backend.py`. | **100%** | Phần mở rộng OAuth2 & Feedback (W5-6) tạm gác theo kế hoạch ("làm nếu đủ thời gian") để ưu tiên benchmark Tuần 7. |

## Công việc đã thực hiện:

##### **1. Hoàn thiện Semantic Scholar API Key & Backend REST API chạy LangGraph nền (W5-1, W5-7)**

- **Tích hợp Semantic Scholar API Key chính thức:**
  - Đã nhận khóa API học thuật từ Allen Institute for AI, cấu hình vào `backend/.env` với header `x-api-key`.
  - Theo khuyến cáo của Semantic Scholar, đã tinh chỉnh `aiolimiter` xuống dưới ngưỡng 1 req/s (`time_period=1.2s`) trong `backend/app/tools/search_papers.py`. Kiểm thử tích hợp thật (`test_live_semantic_scholar_search_dod_criteria`) đã vượt qua.
- **Bộ quản lý phiên & REST API chuẩn Spec 02 (`session_runner.py`, `research.py`):**
  - Triển khai `ResearchSessionRunner` chạy đồ thị LangGraph 10 node dưới dạng tác vụ nền `asyncio.Task`, hỗ trợ nhiều phiên đồng thời và khóa `asyncio.Lock` theo từng phiên để đảm bảo `POST /api/v1/research/{id}/resume` hoạt động **idempotent**.
  - Cung cấp đầy đủ các endpoint: `POST /start`, `POST /upload-pdf`, `GET /{id}`, `POST /{id}/resume`, `POST /{id}/cancel`, `GET /{id}/report`, `GET /{id}/export`, `GET /{id}/graph`, `GET /api/v1/graph/node/{node_id}` cùng mã lỗi chuẩn `404 / 409 / 422 / 503`.
  - **Sửa lỗi truyền PDF upload vào Graph State:** Khi người dùng tải PDF ngay sau `/start`, danh sách tệp được đính kèm tất định tại bước resume HITL 1 (`plan_approval_node`) vào `user_uploaded_files` trước khi vào `reader_node`, đồng thời bổ sung metadata `REF_PDF_X` vào `sources` để Citation Guard và báo cáo nhận diện đầy đủ.
- **Upload PDF an toàn (`upload_service.py` — W5-7):**
  - Kiểm tra chữ ký tệp PDF thật (`%PDF-`) thay vì chỉ dựa vào đuôi `.pdf`, kiểm tra MIME, giới hạn dung lượng <= 25 MB, làm sạch tên tệp chống tấn công path traversal (`../../`) và lưu trữ cô lập ngoài thư mục web tại `backend/.data/uploads/{session_id}/`.

##### **2. WebSocket Streaming v1 với Bộ đệm & Cơ chế Replay (W5-2)**

- Nâng cấp `backend/app/api/websocket.py` với lớp `WebSocketManager`:
  - Chuẩn hóa khung sự kiện `v1`: `{"v": 1, "event_id": int, "session_id": str, "type": str, "ts": ISO8601, "payload": {}}`.
  - Duy trì bộ đệm 500 sự kiện gần nhất cho mỗi phiên; khi client mất mạng và kết nối lại qua `/ws/{session_id}?last_event_id=N`, server tự động phát lại chính xác các sự kiện bị lỡ (`event_id > N`).
  - Hỗ trợ khung `HEARTBEAT` định kỳ và tương thích sự kiện vòng lặp Windows (`WindowsSelectorEventLoopPolicy`).

##### **3. Tích hợp Frontend React: Cấu hình Phiên, Tiến trình Thời gian thực & 3 Modal HITL (W5-3)**

- **Hook `useResearchWebSocket.ts`:** Tự động nạp lại trạng thái phiên khi tải lại trang (F5), kết nối WebSocket v1, tự động reconnect với exponential backoff kèm `last_event_id`, và ánh xạ đầy đủ 13 trạng thái phiên (`SessionStatus`) sang thanh tiến trình và thanh **ngân sách Token**.
- **Màn hình 1 — Khởi tạo & Cấu hình (`ResearchInput.tsx`):** Hỗ trợ nhập đề tài (kiểm tra lỗi viền đỏ), chọn độ sâu khảo sát (`Quick` / `Standard` / `Deep`), khoảng năm xuất bản (`year_from` đến `year_to`), kéo thả tệp PDF <= 25 MB và danh sách URL ưu tiên.

*Hình 1: Màn hình khởi tạo chủ đề, cấu hình độ sâu, khoảng năm xuất bản và tải PDF nền tảng.*

- **Màn hình 2 — Giám sát tiến trình & 3 Modal HITL độc lập (`ResearchProgress.tsx`):**
  - Hiển thị thanh tiến trình 6 giai đoạn, thanh ngân sách token (`tokens_used / 150,000`), nhật ký thời gian thực, danh sách nguồn phát hiện và nút Hủy phiên.
  - **Modal HITL 1 (Duyệt kế hoạch — UC-03):** Cho phép xem, thêm/xóa (giới hạn 3–5 câu hỏi), sửa nội dung câu hỏi phụ và chọn nguồn `Academic` hoặc `Web`.

*Hình 2: Modal HITL 1 phê duyệt và hiệu chỉnh 3-5 câu hỏi phụ nghiên cứu.*

  - **Modal HITL 2 (Tuyển chọn nguồn — UC-12):** Hiển thị danh sách nguồn ứng viên kèm badge **Tier 1 / 2 / 3**, năm xuất bản, số trích dẫn và đoạn trích tóm tắt; cho phép tick chọn nguồn trước khi đọc sâu và lập chỉ mục Qdrant.

*Hình 3: Modal HITL 2 tuyển chọn nguồn tài liệu kèm phân hạng Tier 1/2/3.*

  - **Modal HITL 3 (Duyệt bản nháp & Viết lại — UC-14):** Hiển thị bản nháp báo cáo 5 phần, cho phép Phê duyệt xuất bản hoặc Yêu cầu viết lại kèm phản hồi cụ thể theo từng phần (kiểm soát giới hạn tối đa 2 lượt viết lại).

*Hình 4: Modal HITL 3 duyệt bản nháp báo cáo 5 phần và yêu cầu viết lại.*

##### **4. Màn hình Báo cáo Chuyên khảo, Citation Popover & Xuất Đa định dạng (W5-4, UC-08, UC-11)**

- **Backend Export (`export_service.py`, `export.py`):**
  - Xuất **Markdown (`.md`)** nguyên bản.
  - Xuất **PDF (`.pdf`)** trực tiếp từ Markdown sang HTML sang khổ A4 bằng **PyMuPDF Story** (hỗ trợ đầy đủ phông tiếng Việt UTF-8 và bảng so sánh mà không cần cài thêm thư viện GTK hệ thống).
  - Xuất **BibTeX (`.bib`)** biên dịch được trên Overleaf/LaTeX: tự động sinh `@article` cho bài báo có đủ tác giả, năm, DOI và fallback sang `@misc` kèm `\url{...}` khi thiếu metadata.
- **Frontend (`ReportView.tsx`):** Render Markdown kèm thanh Mục lục điều hướng, bảng chỉ số phiên (Số nguồn, Coverage Score, Token sử dụng), biến mọi thẻ trích dẫn `[^REF_X]` thành nút tương tác mở **Citation Popover** (xem ngay Tiêu đề, Tác giả, Năm, DOI, Tier, đoạn trích và liên kết gốc) cùng 3 nút tải `.md`, `.pdf`, `.bib`.

*Hình 5: Màn hình xem báo cáo chuyên khảo kèm Citation Popover cho nguồn REF_1 và nút xuất Markdown/PDF/BibTeX.*

##### **5. Trực quan hóa Đồ thị Tri thức Neo4j (W5-5, UC-09)**

- **Backend (`graph.py`, `neo4j_service.py`):** Bổ sung endpoint `GET /api/v1/graph/node/{node_id}` trả về thuộc tính nút và các nút láng giềng 1-hop; trả về `{"enabled": false}` khi `ENABLE_NEO4J=false` và mã lỗi `503` khi dịch vụ Neo4j không phản hồi.
- **Frontend (`KnowledgeGraph.tsx`):** Vẽ đồ thị tương tác bằng `react-force-graph-2d` phân màu rõ rệt cho 4 loại nút (`Source`, `Concept`, `Author`, `Finding`), hỗ trợ tìm kiếm, lọc theo loại nút (tự động loại bỏ cạnh treo tránh lỗi render), phóng to/thu nhỏ, panel chi tiết nút khi click, và giao diện thông báo pluggable rõ ràng khi tắt Neo4j.

*Hình 6: Màn hình Đồ thị tri thức tương tác hiển thị các nút Source, Concept, Author, Finding và quan hệ liên kết.*

##### **6. Kiểm thử Tự động, Cổng Chất lượng & UAT Trình duyệt (W5-8)**

- Xây dựng server demo/UAT cục bộ `scripts/run_demo_backend.py` dùng `FakeLLM` xác định để chạy kiểm thử toàn luồng giao diện (4 màn hình + 3 điểm ngắt HITL) trên trình duyệt mà không tốn quota API.
- **Kết quả kiểm thử & Cổng chất lượng:**
  - **Backend Unit Tests (`pytest -m "not integration and not e2e"`):** **97/97 PASSED** (bổ sung 7 test mới cho REST API, WebSocket replay, PDF upload an toàn, truyền PDF vào graph state, Export `.md/.pdf/.bib` và Graph `enabled=false/503`).
  - **Live Search Integration Tests:** **2/2 PASSED** (cả Tavily và Semantic Scholar API Key thật).
  - **Ruff & Mypy:** **0 lỗi** trên toàn bộ **62 tệp nguồn**; đã gỡ bỏ hoàn toàn mọi ngoại lệ nợ kỹ thuật scaffold khỏi `pyproject.toml`.
  - **Frontend Production Build (`tsc -b && vite build`):** **PASSED** (0 lỗi TypeScript, build trong 582ms).

*Hình 7: Kết quả chạy kiểm thử tự động 97/97 unit tests, integration test Semantic Scholar live, Ruff/Mypy 62 tệp và Frontend production build.*

---

#### **CÔNG VIỆC CÒN TỒN ĐỌNG**

- **Chức năng mở rộng Google OAuth2 & Phản hồi nguồn cá nhân hóa (W5-6 — UC-10, UC-13):** Tạm gác theo phân loại ưu tiên trong `docs/plan.md` (*"mở rộng, làm nếu đủ thời gian"*) để tập trung nguồn lực cho giai đoạn Đánh giá thực nghiệm (Tuần 7).
- **Bộ test Playwright E2E tự động trong CI (phần còn lại của W5-8):** Đã hoàn thiện server giả lập `run_demo_backend.py` và chạy UAT trọn luồng trên trình duyệt; sẽ đóng gói kịch bản Playwright chạy tự động ở bước kiểm thử tích hợp cuối.

---

#### **MỤC TIÊU TIẾP THEO (TUẦN 7: ĐÁNH GIÁ THỰC NGHIỆM & BENCHMARK — W6-1 ĐẾN W6-6)**

- **Chạy bộ Benchmark 10 Test Cases (W6-1):** Thực thi đủ 10 kịch bản chuẩn (`TC01`–`TC10`), mỗi TC chạy lặp 3 lần để đo phương sai; ghi nhận SRR, Faithfulness, Citation Validity, ANL, thời gian, token và chi phí vào `benchmark_results.json`.
- **LLM-as-a-Judge & Hiệu chỉnh nhãn tay (W6-2):** Đánh giá Faithfulness bằng mô hình độc lập, đối chiếu hiệu chỉnh trên 20–30 luận điểm gán nhãn thủ công và báo cáo tỷ lệ đồng thuận.
- **So sánh Baseline Đồ án 2 (W6-3):** Chạy lại hệ thống baseline Đồ án 2 trên cùng bộ 10 TC và cùng thước đo để lập bảng so sánh công bằng.
- **Thí nghiệm Ablation (W6-4):** Thực nghiệm lược bỏ từng thành phần (không Reflector, không Citation Guard, không HITL) để định lượng đóng góp thực tế của từng mô-đun.
- **Phân tích lỗi, tinh chỉnh prompt & đo NFR thực tế (W6-5, W6-6):** Đóng băng phiên bản prompt tối ưu và cập nhật toàn bộ số liệu đo thực tế (thời gian, chi phí, token) vào báo cáo cuối kỳ.
