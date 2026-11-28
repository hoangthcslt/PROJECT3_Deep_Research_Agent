# BÁO CÁO TIẾN ĐỘ ĐỊNH KỲ
## HỌC PHẦN PROJECT 3

**Thông tin về sinh viên:**
* **Họ và tên SV:** Nguyễn Đình Hoàng &emsp;&emsp; **Mã sinh viên:** 20235086
* **Họ và tên SV:** Lục Anh Tuấn &emsp;&emsp;&emsp;&emsp;&nbsp; **Mã sinh viên:** 20235237
* **Hệ đào tạo:** Cử nhân
* **Báo cáo tiến độ:** Tuần 3 – Tuần 4

---

### BẢNG TIẾN ĐỘ CÔNG VIỆC ĐỊNH KỲ

| STT | Thời gian thực hiện | Công việc dự kiến thực hiện (theo đề cương / kế hoạch) | Công việc đã thực hiện (liệt kê) | Mức độ hoàn thành so với dự kiến | Các vấn đề còn tồn tại |
|---|---|---|---|---|---|
| 1 | **Tuần 3**<br>*(Hạ tầng, Dịch vụ nền, 5 Tools cốt lõi & Quality Baseline)* | - Thiết lập quality baseline (`ruff`, `mypy`, `pytest` offline).<br>- Smoke test (`check_env.py`) và cấu hình bảo mật.<br>- Đấu nối hạ tầng 3 DB: PostgreSQL, Qdrant, Neo4j Aura.<br>- Lập trình 5 công cụ cốt lõi: `search_papers`, `search_web`, `read_url`, `parse_pdf`, `extract_findings`.<br>- Tích hợp `llm_service` và bộ quản lý ngân sách `SessionBudget`. | - Hoàn thiện cấu hình CI/CD và pre-commit, socket blocker chặn mạng trong unit test.<br>- Chạy `check_env.py` đạt 8/8 thành phần.<br>- Alembic migration 6 bảng PostgreSQL + setup checkpointer `PostgresSaver`.<br>- Triển khai Qdrant vector 768d + Neo4j Aura cloud (`MERGE` idempotent, ràng buộc kép).<br>- Hoàn thiện Semantic Scholar (aiolimiter 1 req/s, cache SQLite 7 ngày), Tavily async, `read_url` chống SSRF, `parse_pdf` giữ bảng Markdown.<br>- Bóc tách phát hiện `<Claim, Evidence, Source_ID>` với prompt có phiên bản và bọc chống prompt injection. | **100%** | Khóa API cá nhân của Semantic Scholar đang chờ duyệt; tạm dùng shared pool có rate limiter và cache SQLite. |
| 2 | **Tuần 4**<br>*(Lõi LangGraph, 3 Điểm ngắt HITL, Guardrails & CLI Runner)* | - Định nghĩa `DeepResearchState` chuẩn hóa.<br>- Dựng đồ thị LangGraph gồm 7 node xử lý và 3 node HITL độc lập.<br>- Hiện thực hóa cạnh điều kiện hội tụ và circuit breaker.<br>- Xây dựng Reflector chấm điểm toán học theo sub-questions.<br>- Hiện thực hóa Citation Guardrail ("No Citation, No Claim") và Content Safety.<br>- Xây dựng bộ công cụ chạy tương tác CLI Runner.<br>- Viết bộ kiểm thử đồ thị tự động (kịch bản TC01, TC02, TC10). | - Hoàn thiện `DeepResearchState` (Spec 02) kèm reducer khử trùng URL/DOI.<br>- Đồ thị 10 node: `planner`, `plan_approval`, `searcher`, `source_curation`, `reader`, `extractor`, `kg_builder`, `reflector`, `synthesizer`, `report_review`. Tuân thủ Rule 2 (không gọi LLM trước `interrupt()`).<br>- Reflector chấm điểm toán học, threshold 0.75, sinh tối đa 2 gaps.<br>- Citation Guardrail lọc bỏ citation ảo giác, xác thực evidence trong chunk nguồn, kiểm tra link sống (HEAD + GET fallback).<br>- Content Safety phát hiện mã độc/injection.<br>- Script CLI `scripts/run_research_cli.py` hỗ trợ tương tác 3 điểm ngắt HITL.<br>- Bộ test 90 unit tests xanh 100% offline, kiểm chứng cả TC10 không bịa nguồn. | **100%** | Không có |

---

### CÔNG VIỆC ĐÃ THỰC HIỆN CHI TIẾT

#### 1. Nâng cấp chuẩn hóa hạ tầng, cơ sở dữ liệu và chất lượng mã nguồn (Quality Baseline & Databases)
* **Thiết lập chuẩn mực chất lượng mã nguồn (W3-8):**
  * Cấu hình linter `ruff`, type checker `mypy` nghiêm ngặt và `pytest` phân tầng rõ ràng (`unit`, `integration`, `e2e`).
  * Xây dựng cơ chế cô lập mạng socket blocker trong `conftest.py`: tự động chặn toàn bộ kết nối mạng ngoại vi trong quá trình chạy unit test, đảm bảo test suite chạy độc lập 100% offline và không tiêu tốn token.
  * Cài đặt Git pre-commit hook ngăn chặn commit nhầm file bí mật (`.env`, private keys).
* **Khởi tạo và di chuyển lược đồ PostgreSQL (W3-2):**
  * Định nghĩa mô hình SQLAlchemy hoàn chỉnh cho 6 bảng theo Spec 02: `users`, `user_preferences`, `research_sessions`, `sources`, `source_feedback`, `final_reports` cùng Enum 13 trạng thái phiên (`SessionStatus`).
  * Tạo migration tự động bằng Alembic (`alembic upgrade head`) và script khôi phục cơ sở dữ liệu `scripts/reset_db.py`.
  * Khởi tạo bảng lưu vết trạng thái checkpoint bằng `PostgresSaver.setup()` phục vụ Human-In-The-Loop.
* **Tích hợp cơ sở dữ liệu Vector và Graph (W3-5):**
  * **Qdrant Vector DB:** Thiết lập collection `research_knowledge_base` với vector 768 chiều (cosine), payload index trên `session_id`, bắt buộc lọc theo `session_id` để cô lập dữ liệu hoàn toàn giữa các phiên.
  * **Neo4j Aura Cloud:** Chuyển đổi linh hoạt hỗ trợ instance Neo4j Aura cloud (`ENABLE_NEO4J`), thiết lập ràng buộc duy nhất phức hợp `(session_id, ref_id)` trên `Source` và `author_id` trên `Author`; thực thi ghi dữ liệu bằng lệnh `MERGE` idempotent tuyệt đối, không gây trùng lặp nút khi chạy lại.
* **Bộ kiểm tra môi trường tự động (W3-0, W3-1):**
  * Xây dựng script `scripts/check_env.py` kiểm tra tự động 8/8 thành phần trọng yếu: `.env`, Gemini LLM, Gemini Embedding 768d, Tavily Search, Semantic Scholar, PostgreSQL, Qdrant, Neo4j Aura.

![Minh chứng 1: Hạ tầng Docker & Kết nối 8/8 dịch vụ (check_env.py)](images/minh_chung_1_ha_tang_check_env.png)
*Hình 1: Minh chứng hạ tầng Docker container, trạng thái migration Alembic và kết quả kiểm tra smoke test 8/8 dịch vụ.*

#### 2. Hiện thực hóa bộ 5 công cụ cốt lõi & Hàng rào an toàn (Core Tools & Security Guardrails)
* **Tìm kiếm học thuật đa nguồn (W3-3):**
  * `search_papers.py`: Đấu nối Semantic Scholar API với bộ điều phối tốc độ `aiolimiter` (1 req/s), cơ chế retry exponential backoff (`tenacity`), trích xuất thông tin tác giả, DOI và năm xuất bản.
  * `search_web.py`: Đấu nối Tavily Search API bất đồng bộ phục vụ tìm kiếm các tài liệu kỹ thuật mới nhất.
  * `cache.py`: Tích hợp bộ đệm SQLite nội bộ (`.cache/search_cache.sqlite`) lưu trữ kết quả tìm kiếm với TTL 7 ngày nhằm tiết kiệm quota và tăng tốc độ phản hồi.
* **Đọc sâu tài liệu & Phòng chống tấn công mạng (W3-4, W4-6):**
  * `read_url.py`: Tích hợp cơ chế bảo vệ SSRF chủ động (phân giải DNS và chặn triệt để dải IP private, loopback, link-local, AWS metadata ngay cả khi bị chuyển hướng HTTP Redirect), giới hạn tải 5MB, timeout 15s và làm sạch mã nhúng/script.
  * `parse_pdf.py`: Sử dụng `pymupdf4llm` bảo toàn nguyên vẹn cấu trúc bảng Markdown từ PDF đa cột; tự động phát hiện và cảnh báo các file PDF scan thiếu lớp văn bản (text layer).
  * `content_safety.py`: Bộ lọc kiểm duyệt chủ đề độc hại (vũ khí, tấn công mạng, khai thác bảo mật); phát hiện và vô hiệu hóa các mẫu injection (`ignore previous instructions...`).
* **Bóc tách tri thức có đối soát bằng chứng (W3-7):**
  * `extract_findings.py`: Xây dựng prompt có phiên bản `extract_findings_v1.py` được đóng gói trong các delimiter an toàn `<<<DOCUMENT_DATA_START>>>`.
  * Cơ chế đối soát xác thực: bắt buộc chuỗi `evidence` phải tồn tại thực tế trong đoạn văn bản nguồn; tự động loại bỏ các luận điểm bị ảo giác và gán nhãn tất định mã nguồn `source_ids`.

#### 3. Điều phối LLM và Giám sát ngân sách phiên (LLM Service & SessionBudget - W3-6)
* Xây dựng lớp trừu tượng `LLMService` sử dụng SDK mới nhất `google-genai` (v1beta), hỗ trợ ép kiểu đầu ra có cấu trúc (Structured JSON Mode) qua Pydantic schema, tích hợp retry khi gặp lỗi tạm thời (503/429).
* Hiện thực hóa `SessionBudget` quản lý nghiêm ngặt 4 giới hạn cứng:
  * Ngân sách tối đa 150.000 tokens/phiên.
  * Tối đa 3 vòng lặp phản tư (`max_loops = 3`).
  * Tối đa 2 lần yêu cầu viết lại báo cáo (`max_rewrites = 2`).
  * Thời gian phiên tối đa 300 giây.
  * Chạm trần ngân sách sẽ kích hoạt ngoại lệ `BudgetExhaustedError` chuyển trạng thái phiên sang `FAILED`, không để rò rỉ chi phí API ngoài tầm kiểm soát.

#### 4. Hiện thực hóa lõi LangGraph State Machine 10 Nodes & 3 Điểm ngắt HITL (W4-1, W4-2, W4-3, W4-4, W4-8)
* **Đặc tả trạng thái `DeepResearchState` (W4-1):**
  * Cấu trúc TypedDict chứa đầy đủ thông tin: `research_question`, `depth`, `year_range`, `research_plan`, `sources`, `approved_source_ids`, `documents`, `findings`, `coverage_score`, `sub_question_scores`, `tokens_used`, `rewrite_count`, `report`, `errors`.
  * Reducer chuyên biệt `_merge_unique_sources` tự động gộp và khử trùng các nguồn phát hiện qua các vòng lặp theo URL và DOI.
* **Quy trình nhận thức 10 Nodes phân lập (W4-2):**
  * Tuân thủ triệt để Quy tắc kiến tắc số 2: **Mỗi điểm ngắt HITL là một node độc lập, không gọi LLM trước `interrupt()` trong cùng một node**.
  * Quy trình thực thi:
    $$\text{START} \rightarrow \text{planner} \rightarrow \text{plan\_approval (HITL 1)} \rightarrow \text{searcher} \rightarrow \text{source\_curation (HITL 2)} \rightarrow \text{reader} \rightarrow \text{extractor} \rightarrow \text{kg\_builder} \rightarrow \text{reflector} \rightarrow \text{synthesizer} \rightarrow \text{report\_review (HITL 3)} \rightarrow \text{END}$$

![Minh chứng 5: Sơ đồ Kiến trúc Đồ thị LangGraph 10 Nodes & 3 Điểm ngắt HITL](images/minh_chung_5_so_do_langgraph_10_node.png)
*Hình 2: Sơ đồ topology 10 nodes (7 node xử lý + 3 node HITL) với vòng lặp phản tư và hàng rào Citation Guardrail.*
* **Reflector chấm điểm toán học & Cạnh điều kiện (W4-3, W4-4):**
  * Reflector đánh giá độc lập từng câu hỏi phụ bằng structured output (`SubQuestionEvaluation`), tính trung bình toán học thành `coverage_score`.
  * Nếu `coverage_score >= 0.75` hoặc `loop_count >= 3`: chuyển tiếp sang Synthesizer.
  * Nếu `coverage_score < 0.75` và `loop_count < 3`: sinh tối đa 2 `knowledge_gaps` mục tiêu và quay lại Searcher thu thập bổ sung.
* **Tổng hợp báo cáo và Vòng lặp phản hồi HITL 3 (W4-8):**
  * Synthesizer tạo báo cáo 5 phần chuẩn học thuật, bắt buộc trích dẫn inline `[^REF_X]`.
  * Node `report_review` cho phép người dùng duyệt hoặc nhập yêu cầu viết lại kèm danh sách các phần cần sửa đổi; kiểm soát chặt chẽ giới hạn 2 lần viết lại, ngăn chặn lặp vô tận.

#### 5. Hàng rào kiểm định trích dẫn Citation Guardrail (W4-5)
* Hiện thực hóa nguyên tắc sống còn **"No Citation, No Claim"**:
  * Quét toàn bộ thẻ trích dẫn `[^REF_X]` trong văn bản báo cáo.
  * Đối chiếu với danh mục tài liệu đã được duyệt; tự động loại bỏ các thẻ trích dẫn ảo giác khỏi văn bản báo cáo nháp.
  * Kiểm tra tính hợp lệ và truy cập được của các liên kết: áp dụng chiến lược gửi request HTTP `HEAD`, nếu bị từ chối sẽ tự động fallback sang `GET` (stream), chấp nhận mã phản hồi 2xx và 3xx sau redirect, kiểm tra tính phân giải của DOI.
  * Quét và cảnh báo các câu khẳng định số liệu/kết quả thiếu nguồn trích dẫn chứng minh.

#### 6. Giao diện dòng lệnh tương tác CLI Runner & Nhật ký kiểm toán (W4-7, W4-10)
* Xây dựng script dòng lệnh hoàn chỉnh `scripts/run_research_cli.py`:
  * Cho phép người dùng tương tác trực tiếp qua terminal tại cả 3 điểm ngắt HITL: phê duyệt/sửa kế hoạch nghiên cứu, chọn nguồn tài liệu cần đọc sâu bằng số thứ tự, đọc trước báo cáo và yêu cầu viết lại.
  * Hỗ trợ cờ `--no-hitl` để chạy tự động hóa hoàn toàn phục vụ chạy benchmark và đánh giá số lượng lớn.
  * Tích hợp tính toán token tiêu thụ và ước tính chi phí thực thi theo thời gian thực.
* Xây dựng `audit_logger.py` ghi nhận nhật ký JSON có cấu trúc (`session_id`, `node`, `event`, `latency_ms`, `tokens_used`).

![Minh chứng 4: Chạy thực tế Pipeline LangGraph qua CLI Runner](images/minh_chung_4_langgraph_cli_execution.png)
*Hình 3: Quá trình chạy thực tế pipeline qua CLI Runner trải qua 3 điểm ngắt HITL và xuất báo cáo.*

#### 7. Đánh giá chất lượng và kiểm thử toàn diện (Testing & Quality Gate - W4-9)
* **Kết quả kiểm thử:**
  * Toàn bộ **90 unit tests** trong `backend/tests/unit/` đều vượt qua thành công (**100% PASSED**), chạy offline chỉ trong **9.18 giây**.
  * **6/6 live integration tests** vượt qua trên các dịch vụ thật (Postgres, Qdrant, Neo4j Aura Cloud, Tavily).
  * Bộ test đồ thị `test_graph_flow.py` mô phỏng đầy đủ luồng chạy qua 3 điểm ngắt HITL, vòng lặp viết lại báo cáo, cơ chế circuit breaker và kịch bản đặc biệt **TC10** (đề tài không có công trình công bố: hệ thống tự động từ chối bịa nguồn, nêu rõ hiện trạng thiếu dữ liệu và hoàn tất minh bạch).
* **Tuân thủ chuẩn mã nguồn:**
  * Linter `ruff`: 0 cảnh báo, 0 lỗi trên toàn bộ backend và thư mục scripts.
  * Type checker `mypy`: 0 lỗi trên 56 tệp mã nguồn (đã gỡ bỏ 4 module scaffold khỏi danh sách bỏ qua).

![Minh chứng 2: Kiểm thử tự động (90 Unit Tests Offline & 6 Live Integration Tests)](images/minh_chung_2_kiem_thu_tu_dong.png)
*Hình 4: Toàn bộ 90 unit tests chạy offline không cần mạng và 6 live integration tests đều vượt qua.*

![Minh chứng 3: Chuẩn chất lượng mã nguồn (Ruff Linter & Mypy Type Checker)](images/minh_chung_3_linter_type_check.png)
*Hình 5: Đạt chuẩn 100% linter Ruff và type check Mypy trên 56 tệp mã nguồn.*

---

### CÔNG VIỆC CÒN TỒN ĐỌNG
1. **API Key Semantic Scholar:** Đang chờ duyệt cấp khóa chính thức từ viện Allen AI. Trong thời gian này, hệ thống đã có giải pháp thay thế hoàn hảo: sử dụng pool dùng chung kèm giới hạn tốc độ 1 req/s (`aiolimiter`), cơ chế thử lại (`tenacity`) và lưu trữ đệm SQLite lâu dài (`search_cache.sqlite`).

---

### MỤC TIÊU TIẾP THEO (TUẦN 5: GIAO DIỆN WEB & TÍCH HỢP HỆ THỐNG)
1. **REST API Endpoint hoàn chỉnh (W5-1):** Triển khai đầy đủ các endpoint theo thiết kế báo cáo (`/research/start`, `/resume`, `/cancel`, `/report`, `/export`, `/graph`). Đảm bảo khả năng chạy nền đồ thị và quản lý phiên đồng thời.
2. **WebSocket Streaming thời gian thực (W5-2):** Đóng gói bộ phát sự kiện (`event_id`, `type`, `session_id`, `payload`, `ts`), bộ đệm sự kiện và cơ chế phát lại (replay) theo `last_event_id` khi mất kết nối mạng giữa chừng.
3. **Tích hợp giao diện người dùng Frontend React (W5-3, W5-4):**
   * Hook `useResearchWebSocket` đồng bộ trạng thái đồ thị LangGraph với giao diện.
   * Xây dựng 3 modal tương tác HITL (duyệt plan, lọc nguồn, duyệt/viết lại báo cáo).
   * Màn hình xem báo cáo: render Markdown tương tác, popover xem nhanh metadata nguồn khi di chuột vào trích dẫn `[^REF_X]`.
4. **Xuất báo cáo đa định dạng (W5-4, UC-11):** Xuất báo cáo ra định dạng Markdown (`.md`), PDF in ấn và tệp trích dẫn học thuật BibTeX (`references.bib`) chuẩn LaTeX/Overleaf.
5. **Trực quan hóa đồ thị tri thức (W5-5, UC-09):** Hiển thị mạng lưới quan hệ giữa Bài báo, Tác giả và Khái niệm khoa học từ Neo4j Aura.
