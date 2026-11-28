# 01. CA SỬ DỤNG (UC-01..UC-14)

Nguồn sự thật cho hành vi từng chức năng. Mỗi UC có sơ đồ PlantUML dạng văn bản trong `uml/` (đọc trực tiếp được): `ucNN_ucd.puml` (use case), `ucNN_seq.puml` (tuần tự; UC-10, 13, 14 chia a/b), `ucNN_act.puml` (hoạt động), `bceNN.puml` (lớp Boundary-Control-Entity).

Nhóm: UC-01..08 = Core MVP; UC-09..14 = Extended (UC-12, 13, 14 là bổ sung so với tài liệu đầu).

## UC-01: Khởi tạo chủ đề và cấu hình nghiên cứu
- **Tác nhân chính:** Người dùng (Researcher) | **Phụ/dịch vụ:** PyMuPDF4LLM, Gemini Embedding (khi có PDF)
- **Mục tiêu:** Tạo một phiên nghiên cứu mới từ đề tài, năm xuất bản, độ sâu và tệp PDF nền tảng (tùy chọn).
- **Kích hoạt:** Người dùng nhấn Start trên màn hình nhập đề tài.
- **Tiền điều kiện:** Hệ thống hoạt động; (tùy chọn) người dùng đã đăng nhập theo UC-10.
- **Hậu điều kiện:** Phiên có `status = INITIALIZED`, có `session_id`; PDF (nếu có) đã được bóc tách và lập chỉ mục trong Qdrant; WebSocket đã mở.
- **Quan hệ UML:** `<<include>>` UC-02, UC-04; được UC-10 mở rộng (`<<extend>>`). | **Yêu cầu:** F01; NFR-05.

**Luồng chính**
1. Người dùng nhập đề tài, chọn năm xuất bản và độ sâu (`Quick`/`Standard`/`Deep`).
2. Người dùng đính kèm PDF (tùy chọn) và nhấn Start.
3. Giao diện kiểm tra sơ bộ rồi gửi `POST /research/start`.
4. Backend validate (đề tài không trống, MIME là PDF, kích thước <= 25 MB).
5. Backend tạo bản ghi `research_sessions`; nếu có PDF thì parse, chunk, embed và lưu vào Qdrant.
6. Backend trả `session_id`; giao diện mở WebSocket (UC-04) và chuyển sang màn hình tiến trình.

**Ngoại lệ / rẽ nhánh**
- Đề tài trống: giao diện báo lỗi viền đỏ, không gửi yêu cầu.
- Tệp không phải PDF hoặc lớn hơn 25 MB: backend trả 422 và từ chối.
- PDF không có text layer (scan): cảnh báo người dùng (rủi ro R-04).

_Sơ đồ:_ `uml/uc01*.puml`, `uml/bce01.puml`

## UC-02: Phân tích yêu cầu đề tài và sinh kế hoạch
- **Tác nhân chính:** Hệ thống (Planner Node) | **Phụ/dịch vụ:** Gemini API
- **Mục tiêu:** Phân loại miền CNTT, trích ràng buộc và phân rã đề tài thành 3-5 câu hỏi phụ bổ trợ nhau.
- **Kích hoạt:** UC-01 hoàn tất và đồ thị LangGraph được khởi chạy.
- **Tiền điều kiện:** Phiên ở trạng thái `INITIALIZED`; còn ngân sách token.
- **Hậu điều kiện:** Có `ResearchPlan` (3-5 sub-questions) được lưu checkpoint; phát sự kiện `PLAN_CREATED`.
- **Quan hệ UML:** Được UC-01 `<<include>>`; `<<include>>` UC-03. | **Yêu cầu:** F02.

**Luồng chính**
1. Planner nạp cấu hình phiên và tóm tắt PDF (nếu có).
2. Gọi Gemini phân loại miền (Computer Vision, NLP, Systems, Security...) và trích ràng buộc.
3. Gọi Gemini phân rã thành câu hỏi phụ: Lý thuyết, SOTA, Dataset/Benchmark, Thách thức và Research Gap.
4. Lưu checkpoint (state và plan) vào PostgreSQL.
5. Phát sự kiện `PLAN_CREATED`, chuyển sang UC-03.

**Ngoại lệ / rẽ nhánh**
- Lỗi hoặc timeout khi gọi LLM: thử lại tối đa 3 lần với exponential backoff.
- Hết lượt thử: `status = FAILED`, phát sự kiện `ERROR` về giao diện.
- Đầu ra LLM không đúng JSON schema: coi là lỗi và thử lại.

_Sơ đồ:_ `uml/uc02*.puml`, `uml/bce02.puml`

## UC-03: Phê duyệt và hiệu chỉnh kế hoạch (HITL 1)
- **Tác nhân chính:** Người dùng | **Phụ/dịch vụ:** LangGraph Checkpointer (PostgreSQL)
- **Mục tiêu:** Cho người dùng kiểm soát kế hoạch khảo sát trước khi hệ thống tốn tài nguyên tìm kiếm.
- **Kích hoạt:** Sự kiện `WAITING_APPROVAL` sau khi Planner chạy xong.
- **Tiền điều kiện:** Phiên ở trạng thái `WAITING_PLAN_APPROVAL`; checkpoint đã lưu.
- **Hậu điều kiện:** Kế hoạch đã duyệt được lưu và đồ thị resume sang Searcher; hoặc phiên bị hủy (`CANCELLED`).
- **Quan hệ UML:** Được UC-02 `<<include>>`. | **Yêu cầu:** F02.

**Luồng chính**
1. Đồ thị gọi `interrupt(PLAN_APPROVAL)` và đóng băng state.
2. Giao diện hiển thị danh sách câu hỏi phụ trong modal.
3. Người dùng thêm, xóa hoặc sửa truy vấn rồi bấm Phê duyệt.
4. Backend validate (3-5 truy vấn, không rỗng) và gửi `Command(resume = plan)`.
5. Đồ thị resume từ checkpoint, chuyển sang Searcher (UC-05).

**Ngoại lệ / rẽ nhánh**
- Người dùng bấm Hủy: `status = CANCELLED`, đóng phiên.
- Kế hoạch không hợp lệ (ít hơn 3 hoặc nhiều hơn 5 truy vấn): báo lỗi, yêu cầu sửa lại.
- Người dùng đóng trình duyệt: phiên giữ trạng thái chờ, có thể quay lại nhờ checkpoint.

_Sơ đồ:_ `uml/uc03*.puml`, `uml/bce03.puml`

## UC-04: Giám sát tiến trình thời gian thực
- **Tác nhân chính:** Người dùng | **Phụ/dịch vụ:** WebSocket Manager (FastAPI)
- **Mục tiêu:** Quan sát luồng suy nghĩ, nguồn tìm thấy và mức tiêu thụ token của agent theo thời gian thực.
- **Kích hoạt:** Giao diện mở kết nối sau UC-01.
- **Tiền điều kiện:** Đã có `session_id` hợp lệ.
- **Hậu điều kiện:** Người dùng thấy toàn bộ sự kiện đến khi phiên kết thúc (`RESEARCH_COMPLETED` hoặc `ERROR`).
- **Quan hệ UML:** Được UC-01 `<<include>>`. | **Yêu cầu:** NFR-02, NFR-06.

**Luồng chính**
1. Giao diện kết nối `ws://.../ws/session_id`.
2. Server kiểm tra phiên, chấp nhận kết nối và replay sự kiện đã đệm.
3. LangGraph phát sự kiện (`NODE_STARTED`, `THOUGHT_DELTA`, `PAPERS_FOUND`, `TOKEN_USAGE`, `HITL_INTERRUPT`, `NODE_COMPLETED`).
4. Server ghi bộ đệm và đẩy JSON về client; giao diện cập nhật log, thanh tiến trình và ngân sách.
5. Khi có sự kiện cuối, server đóng kết nối.

**Ngoại lệ / rẽ nhánh**
- Phiên không tồn tại: từ chối kết nối.
- Mất mạng: client tự động reconnect kèm `last_event_id`, server replay sự kiện bị lỡ.
- Time to first token vượt 2 giây: ghi nhận vi phạm NFR-02.

_Sơ đồ:_ `uml/uc04*.puml`, `uml/bce04.puml`

## UC-05: Thu thập và đọc sâu tài liệu học thuật đa nguồn
- **Tác nhân chính:** Hệ thống (Searcher, Reader Node) | **Phụ/dịch vụ:** Semantic Scholar API, Tavily API, PyMuPDF4LLM
- **Mục tiêu:** Tìm, lọc trùng, xếp hạng và đọc sâu nguồn tài liệu phục vụ các câu hỏi phụ đã duyệt.
- **Kích hoạt:** UC-03 hoàn tất (hoặc UC-06 yêu cầu vòng lặp bổ sung).
- **Tiền điều kiện:** Có danh sách câu hỏi phụ đã duyệt; phiên chưa chạm `SessionBudget`.
- **Hậu điều kiện:** Có tập tài liệu Markdown kèm metadata (DOI, năm, tác giả, URL) sẵn sàng cho Extractor.
- **Quan hệ UML:** Được UC-12 mở rộng (`<<extend>>`); đứng sau UC-03, trước UC-06. | **Yêu cầu:** F03; R-01.

**Luồng chính**
1. Searcher nạp `user_preferences` nếu người dùng đã đăng nhập.
2. Tìm song song Semantic Scholar (giới hạn 1 req/s) và Tavily.
3. Gộp kết quả, lọc trùng theo DOI/URL, gán hạng uy tín Tier 1-3, áp dụng soft penalty theo sở thích (UC-13).
4. Trả 10-15 nguồn ứng viên; người dùng tuyển chọn (UC-12, nếu bật).
5. Reader parse PDF bằng `pymupdf4llm` hoặc lấy nội dung trang web cho từng nguồn đã chọn.
6. Chuyển văn bản Markdown cho Extractor (UC-06).

**Ngoại lệ / rẽ nhánh**
- Semantic Scholar trả 429: backoff (tenacity) và dùng cache SQLite (R-01).
- URL lỗi hoặc chặn bot: bỏ qua, chọn nguồn thay thế hợp lệ.
- Không tìm thấy nguồn phù hợp: Reflector xử lý ở UC-06 (không bịa nguồn).

_Sơ đồ:_ `uml/uc05*.puml`, `uml/bce05.puml`

## UC-06: Bóc tách tri thức và tự đánh giá phản tư
- **Tác nhân chính:** Hệ thống (Extractor, KG Builder, Reflector) | **Phụ/dịch vụ:** Gemini API, Qdrant, Neo4j (tùy chọn)
- **Mục tiêu:** Chuyển văn bản thô thành các phát hiện có cấu trúc, đo độ phủ thông tin và quyết định có lặp tìm kiếm hay không.
- **Kích hoạt:** Reader hoàn tất UC-05.
- **Tiền điều kiện:** Có tài liệu Markdown đã đọc.
- **Hậu điều kiện:** Findings đã lưu; vector đã lập chỉ mục; có quyết định rẽ nhánh (lặp UC-05 hoặc sang UC-07).
- **Quan hệ UML:** Đứng sau UC-05; có thể quay lại UC-05 hoặc sang UC-07. | **Yêu cầu:** F04, F05, FE-01.

**Luồng chính**
1. Chunk văn bản, embed (768 chiều) và upsert vào Qdrant.
2. Gọi LLM trích xuất Problem, Method, Dataset, Baseline, Metric thành danh sách `<Claim, Evidence, Source_ID>`.
3. Nếu `ENABLE_NEO4J = True`: KG Builder ghi Concept/Source/Author/Finding vào Neo4j.
4. Reflector tính `Coverage Score` so với kế hoạch.
5. Nếu đủ thông tin hoặc đã đủ 3 vòng: chuyển sang UC-07.

**Ngoại lệ / rẽ nhánh**
- Coverage < 0,75 và `loop_count` < 3: sinh truy vấn bổ sung, tăng `loop_count`, quay lại UC-05.
- Neo4j tắt hoặc lỗi: bỏ qua bước đồ thị, pipeline cốt lõi không bị ảnh hưởng.
- Chạm trần 150,000 token: `SessionBudget` dừng phiên (`FAILED`).

_Sơ đồ:_ `uml/uc06*.puml`, `uml/bce06.puml`

## UC-07: Tổng hợp báo cáo chuyên khảo và kiểm định trích dẫn
- **Tác nhân chính:** Hệ thống (Synthesizer, Citation Guardrail) | **Phụ/dịch vụ:** Gemini API, Qdrant, nguồn trích dẫn (DOI/URL)
- **Mục tiêu:** Viết báo cáo 5 phần chỉ với các luận điểm có căn cứ, mọi trích dẫn là liên kết sống.
- **Kích hoạt:** UC-06 quyết định đủ thông tin hoặc chạm vòng lặp tối đa.
- **Tiền điều kiện:** Có Findings và vector trong Qdrant.
- **Hậu điều kiện:** Báo cáo nháp đã qua guardrail. Nếu HITL 3 bật (mặc định): lưu checkpoint và phát `WAITING_REPORT_APPROVAL` (UC-14). Nếu tắt: lưu vào `final_reports`, `status = COMPLETED`, phát `RESEARCH_COMPLETED`.
- **Quan hệ UML:** Đứng sau UC-06; được UC-14 mở rộng (`<<extend>>`); đứng trước UC-08. | **Yêu cầu:** F06; FE-05; NFR-01.

**Luồng chính**
1. Với mỗi phần trong 5 phần, truy vấn Qdrant lấy ngữ cảnh liên quan.
2. Gọi LLM viết phần, bắt buộc gắn thẻ `[^REF_X]`.
3. Citation Guardrail tách luận điểm, kiểm tra mỗi luận điểm có trích dẫn.
4. Guardrail kiểm tra từng URL trích dẫn (HTTP 200).
5. Nếu HITL 3 bật (mặc định): lưu checkpoint bản nháp và chuyển sang UC-14. Nếu tắt: lưu báo cáo, `citations_json`, điểm đánh giá vào PostgreSQL và đặt `COMPLETED`.

**Ngoại lệ / rẽ nhánh**
- Luận điểm thiếu căn cứ hoặc link chết: viết lại hoặc loại bỏ luận điểm, verify lại (giới hạn số lần).
- Vẫn không đạt sau giới hạn: loại luận điểm vi phạm thay vì giữ (nguyên tắc No Citation, No Claim).
- Lỗi LLM: thử lại; hết lượt thì `FAILED`.

_Sơ đồ:_ `uml/uc07*.puml`, `uml/bce07.puml`

## UC-08: Xem, tương tác trích dẫn và xuất bản báo cáo (.md)
- **Tác nhân chính:** Người dùng | **Phụ/dịch vụ:** -
- **Mục tiêu:** Đọc báo cáo, xem nhanh thông tin nguồn của từng trích dẫn và tải tệp Markdown.
- **Kích hoạt:** Người dùng mở báo cáo sau khi phiên hoàn tất.
- **Tiền điều kiện:** Phiên ở trạng thái `COMPLETED` (báo cáo đã được duyệt ở UC-14, hoặc HITL 3 tắt).
- **Hậu điều kiện:** Người dùng đã xem và/hoặc tải được tệp `.md`.
- **Quan hệ UML:** Được UC-09 và UC-11 mở rộng (`<<extend>>`). | **Yêu cầu:** F06.

**Luồng chính**
1. Giao diện gọi `GET /research/id/report`.
2. Backend đọc `final_reports` và trả nội dung.
3. Giao diện render Markdown, biến `[^REF_X]` thành liên kết tương tác.
4. Người dùng di chuột để xem popover nguồn; bấm Tải .md để tải xuống.

**Ngoại lệ / rẽ nhánh**
- Chưa có báo cáo: trả 404, hiển thị thông báo chưa sẵn sàng.
- Xuất PDF/BibTeX: chuyển sang UC-11; xem đồ thị: chuyển sang UC-09.

_Sơ đồ:_ `uml/uc08*.puml`, `uml/bce08.puml`

## UC-09: Tương tác và khám phá đồ thị tri thức Neo4j
- **Tác nhân chính:** Người dùng | **Phụ/dịch vụ:** Neo4j
- **Mục tiêu:** Nhìn bức tranh quan hệ Concept, Source, Author, Finding và truy sâu từng nút.
- **Kích hoạt:** Người dùng mở tab Knowledge Graph từ báo cáo.
- **Tiền điều kiện:** Phiên hoàn tất; `ENABLE_NEO4J = True` và đồ thị đã được xây ở UC-06.
- **Hậu điều kiện:** Đồ thị được hiển thị; người dùng xem được chi tiết nút đã chọn.
- **Quan hệ UML:** `<<extend>>` UC-08. | **Yêu cầu:** FE-01.

**Luồng chính**
1. Giao diện gọi `GET /research/id/graph`.
2. Backend chạy Cypher lấy nút và cạnh thuộc các Source của phiên.
3. Giao diện vẽ đồ thị tương tác (zoom, pan, lọc loại nút).
4. Người dùng click nút; backend truy vấn chi tiết và láng giềng; giao diện hiển thị panel.

**Ngoại lệ / rẽ nhánh**
- Neo4j tắt: trả `enabled = false`, báo cáo vẫn dùng bình thường (kiến trúc pluggable).
- Neo4j không phản hồi: trả 503 và thông báo lỗi.

_Sơ đồ:_ `uml/uc09*.puml`, `uml/bce09.puml`

## UC-10: Đăng nhập Google và quản lý hồ sơ sở thích
- **Tác nhân chính:** Người dùng | **Phụ/dịch vụ:** Google OAuth2
- **Mục tiêu:** Gắn lịch sử phiên và hồ sơ sở thích với tài khoản Google để cá nhân hóa kết quả.
- **Kích hoạt:** Người dùng bấm Đăng nhập với Google hoặc mở trang Sở thích.
- **Tiền điều kiện:** Có kết nối tới Google OAuth2.
- **Hậu điều kiện:** Có phiên đăng nhập và bản ghi `users`, `user_preferences`; mọi chỉnh sửa sở thích được lưu.
- **Quan hệ UML:** `<<extend>>` UC-01; `<<include>>` đăng nhập OAuth2 và quản lý sở thích. | **Yêu cầu:** FE-04.

**Luồng chính**
1. Giao diện chuyển hướng tới Google (scope openid, email, profile).
2. Người dùng chọn tài khoản và đồng ý; Google trả authorization code.
3. Backend đổi code lấy ID token, xác thực chữ ký, upsert `users`.
4. Backend lấy hoặc tạo `user_preferences`, trả phiên đăng nhập.
5. Người dùng xem và chỉnh sửa quy tắc sở thích (miền bị loại, mẫu không thích, loại ưa thích, `min_citation_count`).

**Ngoại lệ / rẽ nhánh**
- Người dùng từ chối cấp quyền: tiếp tục ở chế độ khách (không cá nhân hóa).
- ID token không hợp lệ: từ chối đăng nhập, ghi log bảo mật.

_Sơ đồ:_ `uml/uc10*.puml`, `uml/bce10.puml`

## UC-11: Xuất báo cáo PDF và BibTeX
- **Tác nhân chính:** Người dùng | **Phụ/dịch vụ:** Bộ chuyển đổi Markdown sang PDF
- **Mục tiêu:** Có bản in ấn chuyên nghiệp và tệp `references.bib` cho luận văn trên Overleaf/LaTeX.
- **Kích hoạt:** Người dùng chọn Xuất PDF hoặc Xuất BibTeX.
- **Tiền điều kiện:** Phiên hoàn tất, báo cáo đã lưu.
- **Hậu điều kiện:** Người dùng nhận được tệp `.pdf` hoặc `.bib`.
- **Quan hệ UML:** `<<extend>>` UC-08. | **Yêu cầu:** FE-03.

**Luồng chính**
1. Giao diện gọi `GET /research/id/export?format=pdf|bib`.
2. Backend đọc `final_reports`.
3. Với PDF: chuyển Markdown sang HTML sang PDF. Với BibTeX: dựng entry từ `citations_json`.
4. Backend trả tệp đính kèm; người dùng tải xuống.

**Ngoại lệ / rẽ nhánh**
- Không có báo cáo: trả 404.
- Thiếu DOI hoặc metadata: dùng entry `@misc` kèm URL.
- Lỗi chuyển đổi PDF: báo lỗi, vẫn cho tải Markdown.

_Sơ đồ:_ `uml/uc11*.puml`, `uml/bce11.puml`

## UC-12: Tuyển chọn nguồn tài liệu (HITL 2)
- **Tác nhân chính:** Người dùng | **Phụ/dịch vụ:** LangGraph Checkpointer
- **Mục tiêu:** Cho người dùng chọn các nguồn đáng tin trước khi đọc sâu để tiết kiệm token và tăng chất lượng.
- **Kích hoạt:** Searcher trả danh sách nguồn ứng viên.
- **Tiền điều kiện:** Phiên ở trạng thái `SEARCHING`; có 10-15 nguồn.
- **Hậu điều kiện:** Các nguồn đã chọn có `approved = true`; đồ thị resume sang Reader; hoặc phiên bị hủy.
- **Quan hệ UML:** `<<extend>>` UC-05; được UC-13 mở rộng. | **Yêu cầu:** FE-02.

**Luồng chính**
1. Đồ thị gọi `interrupt(SOURCE_CURATION)`; giao diện hiển thị danh sách kèm badge Tier 1/2/3, năm, số trích dẫn.
2. Người dùng tick các nguồn cần đọc sâu (có thể đánh dấu Không thích, UC-13).
3. Người dùng bấm Xác nhận; backend gửi `Command(resume = approved_source_ids)`.
4. Đồ thị lưu lựa chọn và chuyển sang Reader.

**Ngoại lệ / rẽ nhánh**
- Không chọn nguồn nào: báo lỗi 422, yêu cầu chọn ít nhất 1 nguồn.
- Người dùng hủy: `status = CANCELLED`.

_Sơ đồ:_ `uml/uc12*.puml`, `uml/bce12.puml`

## UC-13: Phản hồi nguồn và học sở thích cá nhân
- **Tác nhân chính:** Người dùng | **Phụ/dịch vụ:** Gemini API
- **Mục tiêu:** Từ phản hồi Không thích, hệ thống ghi nhớ và các phiên sau tự động hạ ưu tiên loại tài liệu đó.
- **Kích hoạt:** Người dùng bấm Không thích trên một nguồn (UC-12 hoặc trong báo cáo).
- **Tiền điều kiện:** Người dùng đã đăng nhập (UC-10).
- **Hậu điều kiện:** `user_preferences` được cập nhật; ở phiên sau Searcher áp dụng soft penalty.
- **Quan hệ UML:** `<<extend>>` UC-12; `<<include>>` UC-10; UC-05 sử dụng kết quả. | **Yêu cầu:** FE-04.

**Luồng chính**
1. Người dùng bấm Không thích và nhập lý do (tùy chọn).
2. Backend đọc metadata nguồn (domain, loại, tier); nếu lý do là văn bản tự do thì nhờ LLM chuẩn hóa thành quy tắc.
3. Backend kiểm tra quy tắc không quá rộng, cập nhật `user_preferences`.
4. Giao diện báo Đã ghi nhớ và cho phép Hoàn tác.
5. Phiên sau: Searcher đọc sở thích và trừ điểm mềm cho nguồn khớp quy tắc, kèm ghi chú số nguồn bị hạ ưu tiên.

**Ngoại lệ / rẽ nhánh**
- Quy tắc quá rộng (ví dụ cả một miền lớn): yêu cầu người dùng xác nhận hoặc thu hẹp.
- Số nguồn còn lại quá ít: nới lỏng penalty để tránh cạn nguồn.
- Người dùng chưa đăng nhập: chỉ áp dụng trong phiên hiện tại, không lưu lâu dài.

_Sơ đồ:_ `uml/uc13*.puml`, `uml/bce13.puml`

## UC-14: Review báo cáo và phản hồi viết lại (HITL 3)
- **Tác nhân chính:** Người dùng | **Phụ/dịch vụ:** LangGraph Checkpointer, Gemini API, Citation Guardrail
- **Mục tiêu:** Cho người dùng xem bản nháp, duyệt hoặc yêu cầu chỉnh sửa trước khi báo cáo được chốt.
- **Kích hoạt:** Sự kiện `WAITING_REPORT_APPROVAL` sau khi báo cáo nháp qua Citation Guardrail (UC-07).
- **Tiền điều kiện:** Phiên ở trạng thái `WAITING_REPORT_APPROVAL`; bản nháp đã qua guardrail và đã lưu checkpoint.
- **Hậu điều kiện:** Duyệt: báo cáo được lưu vào `final_reports`, `status = COMPLETED`. Viết lại: quay về `SYNTHESIZING` rồi trở lại điểm ngắt với bản mới. Hủy: `CANCELLED`.
- **Quan hệ UML:** `<<extend>>` UC-07 (điểm mở rộng: sau Citation Guardrail); sau khi duyệt chuyển sang UC-08. | **Yêu cầu:** FE-05; F06.

**Luồng chính**
1. Đồ thị gọi `interrupt(REPORT_REVIEW)`; giao diện hiển thị báo cáo nháp cùng danh sách trích dẫn.
2. Người dùng đọc báo cáo và chọn một trong ba hành động: Phê duyệt, Yêu cầu viết lại hoặc Hủy.
3. Phê duyệt: backend gửi `Command(resume = approve)`; hệ thống lưu `final_reports`, đặt `COMPLETED` và phát `RESEARCH_COMPLETED`; người dùng chuyển sang UC-08.
4. Yêu cầu viết lại: người dùng nhập phản hồi (chung hoặc theo từng phần); backend tăng `rewrite_count`, Synthesizer viết lại các phần được chọn từ ngữ cảnh Qdrant hiện có, Citation Guardrail kiểm tra lại.
5. Đồ thị quay lại điểm ngắt `REPORT_REVIEW` với bản mới (lặp lại bước 1).

**Ngoại lệ / rẽ nhánh**
- Đã đạt giới hạn viết lại (mặc định 2 lần) hoặc chạm trần token: từ chối viết lại thêm, chỉ còn Phê duyệt hoặc Hủy.
- Phản hồi để trống: báo lỗi, yêu cầu nhập nội dung.
- Phản hồi đòi thêm nguồn mới: hệ thống chỉ viết lại từ ngữ cảnh đã có và gợi ý tạo phiên mới (viết lại không kích hoạt tìm kiếm).
- Người dùng đóng trình duyệt: phiên giữ trạng thái chờ nhờ checkpoint.

_Sơ đồ:_ `uml/uc14*.puml`, `uml/bce14.puml`
