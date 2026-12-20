# Kế hoạch Triển khai Đợt Nâng cấp `v1.1` — Mowsis Deep Research Agent

> **Phạm vi:** Chốt bản vá Docker Production (`P1`) + Nâng cấp Chunking cấu trúc sau HITL 2 (`P2`) + Input & Domain Guardrail 2 tầng & HITL 1 thân thiện người mới (`P3`) + HITL 3 toàn diện gồm Surgical Section Rewrite, Version Rollback, Audit Bar, Bounded Targeted Re-Search & Song ngữ `ENG/VIE` kết hợp A+B (`P4`) + Kiểm thử & Phát hành `v1.1` (`P5`).  
> **Trạng thái hiện tại:** **`v1.1` (`P1` → `P5`) ĐÃ HOÀN THÀNH (`2026-12-20`) — TOÀN BỘ CỔNG CHẤT LƯỢNG XANH.**  
> **Nguyên tắc bắt buộc (theo `AGENTS.md`):**
> - **Rule 1 (`No Citation, No Claim`):** Mọi luận điểm sau chunking/rewrite/re-search đều phải đối soát nguồn & `[^REF_X]`, tuyệt đối không bịa đặt.
> - **Rule 2 (HITL node độc lập):** Không gọi LLM trước `interrupt()` trong `plan_approval`, `source_curation`, `report_review`.
> - **Rule 7 (Unit test offline):** Mọi module mới đều có unit test chạy 100% không mạng; không phá vỡ 124 unit tests + 4 Playwright E2E hiện hành.
> - **Rule 8 (Trung thực số liệu):** Không gán kết quả benchmark `v1.0` (`W6-1`) cho bản `v1.1`; nếu đưa số liệu mới vào báo cáo phải đo kiểm chứng riêng.

---

## 0. Bản đồ tổng thể 5 Khối công việc (`P1` → `P5`)

| Mã khối | Tên khối công việc | Chi phí API thêm | Trạng thái | Mục tiêu hoàn thành (DoD) |
|---|---|---:|---|---|
| **P1** | Chốt & commit 2 bản vá Docker Production | **\$0** | **DONE (`2026-12-13`)** | Commit sạch `docker-compose.prod.yml` + `frontend/Dockerfile` đã kiểm chứng 5/5 container `healthy`, cập nhật `AGENTS.md`, `HANDOFF.md`, `plan.md`, `README.md`, `.env.example`. |
| **P2** | HITL 2 / Chunking cấu trúc (Markdown/Table-aware + `[Title \| Section]` + ưu tiên mục Results) | **\$0** | **DONE (`2026-12-20`)** | Module `chunking.py` chạy thuần CPU, không vỡ bảng, không mất mục `Results/Experiments`, `extract_structural_preview` (3k chars), upload-first Web UI, 10/10 unit tests pass. |
| **P3** | Input & Domain Guardrail (2 tầng) + HITL 1 thân thiện người mới (`rationale` + `domain` + preset mục tiêu + `auto_approve_plan` + 1 lượt `replan`) | **\$0** *(chỉ +1 call nếu user bấm Replan)* | **DONE (`2026-12-20`)** | Chặn câu dài/spam/phi nghiên cứu/ngoài CNTT (không chặn nhầm liên ngành), giữ `normalized_topic`; Modal HITL 1 hiện `rationale` + `domain`, hỗ trợ preset, auto-plan & 1 lượt replan, 4/4 unit tests pass. |
| **P4** | HITL 3 an toàn & chính xác (Surgical Section Rewrite + Python References + `draft_history`/Rollback/Diff + Graceful Budget Fallback + Audit Bar + Bounded Targeted Re-Search + Song ngữ `ENG/VIE` A+B + Font PDF tiếng Việt) | **Giảm 50–70% token khi rewrite** *(chọn `output_language` trước: \$0; dịch chuyển đổi tại HITL 3: ~\$0.011/lần có cache; Re-Search chỉ tốn khi user bật)* | **DONE (`2026-12-20`)** | Khóa mục không chọn, Mục 5 không còn orphan citation, không mất bản nháp khi chạm budget, hỗ trợ 1 mini-loop Re-Search, chuyển đổi `VIE/ENG` giữ nguyên 100% `[^REF_X]` và xuất PDF tiếng Việt không lỗi dấu, 6/6 unit tests pass. |
| **P5** | Kiểm thử tích hợp, E2E, đồng bộ `docs/spec/*` + `openapi.json` & gắn tag `v1.1` | **\$0** | **DONE (`2026-12-20`)** | `ruff`, `mypy`, 144 unit tests offline, 5/5 Playwright E2E, `vite build`, đồng bộ `docs/spec/*` + `openapi.json`, và Docker prod rebuild đều xanh. |

---

## 1. Khối `P1` — Chốt bản vá Docker Production (đã kiểm chứng thực tế)

### 1.1. Tệp liên quan (đang có sẵn trên working tree)
- `docker-compose.prod.yml`:
  - Gỡ `env_file: ./backend/.env` khỏi `postgres` và `neo4j` (chặn lộ API key vào DB container & tránh biến Neo4j Aura ghi đè cấu hình Neo4j 5.25 Community).
  - Cố định `NEO4J_AUTH: neo4j/${NEO4J_PASSWORD:?...}`, bỏ `NEO4J_PLUGINS: '["apoc"]'`, và mặc định `NEO4J_USER`/`NEO4J_USERNAME`/`NEO4J_DATABASE=neo4j` trên `backend` (cho phép ghi đè qua `PROD_NEO4J_*`).
- `frontend/Dockerfile`:
  - Dùng `alpine:3.21` + `apk add --no-cache nginx` cho stage runtime (15.3 MB, tránh lỗi EOF CloudFront 8-layer).

### 1.2. Hành động thực thi
1. Cập nhật ngắn mục `W7-1` trong `docs/HANDOFF.md` & `README.md` ghi chú biến tùy chọn `PROD_NEO4J_URI` / `PROD_NEO4J_USER` / `PROD_NEO4J_DATABASE`.
2. Chạy `pytest tests/unit/test_w7_packaging_and_security.py` xác nhận pass.
3. Tạo commit riêng cho P1 (`fix(docker): isolate DB env_file, fix local Neo4j auth/db overrides, and slim alpine nginx runtime`) trước khi bắt đầu code `P2–P4`.

---

## 2. Khối `P2` — Nâng cấp Chunking cấu trúc sau HITL 2 (0 đồng API)

### 2.1. Vấn đề giải quyết
- Khắc phục cắt mù theo ký tự (`_chunk_text`) làm gãy câu, chẻ đôi bảng Markdown (`|...|`).
- Khắc phục mất nửa sau bài báo khoa học (*Experiments / Results / Ablation / Conclusion*) do cắt cứng 6 chunk đầu (`[:max_chunks]`).
- Khắc phục chunk "mồ côi ngữ cảnh" thiếu tên bài báo và tên mục cha khi nhúng vector.
- Khắc phục preview PDF đính kèm ở `planner_node` bị cắt cứng `[:1200]` (chưa đủ hết Abstract/Heading/Conclusion) và khắc phục thứ tự trên Web UI (`/start` chạy trước `/upload-pdf`) khiến Planner trên Web UI chưa nhìn thấy PDF ở vòng đầu.

### 2.2. Thiết kế kỹ thuật chi tiết

#### A. Tạo module mới `backend/app/services/chunking.py` (chạy 100% CPU, không thư viện nặng)
1. **`strip_references_section(text: str) -> str`:**
   - Phát hiện tiêu đề cấp 1–3 hoặc dòng tiêu đề đứng riêng kiểu `References`, `Bibliography`, `Acknowledgments`, `Tài liệu tham khảo` ở **nửa sau tài liệu** (tránh cắt nhầm nếu từ đó xuất hiện ở mục lục đầu bài) và loại bỏ phần danh mục tham khảo phía sau.
2. **`parse_markdown_sections(text: str) -> list[DocumentSection]`:**
   - Duyệt theo dòng, duy trì ngăn xếp tiêu đề phân cấp (`H1 > H2 > H3` → `section_path`, ví dụ `"4. Experiments > 4.2 Ablation"`).
   - Tách nội dung bên trong mỗi mục thành các khối nguyên tử: `table` (các dòng liên tiếp dạng `|...|`), `code` (` ```...``` `), và `prose` (đoạn văn phân cách bằng `\n\n`).
   - Hỗ trợ luôn văn bản không có `#` (từ `read_url`) bằng cách nhận diện tiêu đề dạng `1. Introduction`, `2. Methodology`, `Results`, `Conclusion` làm ranh giới mục nhẹ.
3. **`split_table_preserving_header(table_text: str, max_chars: int) -> list[str]`:**
   - Giữ trọn bảng nếu `len(table_text) <= max_chars`.
   - Nếu bảng vượt `max_chars`, tách theo ranh giới dòng (`\n`) và **tự động lặp lại 2 dòng tiêu đề cột** (`| Col1 | Col2 |` + `| --- | --- |`) ở đầu mỗi mảnh bảng con.
4. **`split_prose_recursive(text: str, chunk_size: int, overlap: int) -> list[str]`:**
   - Tách đệ quy theo thứ tự ưu tiên: `\n\n` → `\n` → ranh giới câu (`(?<=[.!?])\s+`) → khoảng trắng `" "` (chỉ cắt cứng ký tự nếu một token đơn vượt `chunk_size`).
5. **`score_section_priority(section_path: str, has_table: bool, chunk_index: int) -> int`:**
   - Chấm điểm heuristic miễn phí:
     - `Abstract` / `Executive Summary` / `Tóm tắt`: **100**
     - `Experiment` / `Result` / `Evaluation` / `Benchmark` / `Ablation` / `Performance` / `Kết quả` / `Thực nghiệm` (hoặc khối chứa bảng số liệu `has_table=True`): **95**
     - `Method` / `Architecture` / `Approach` / `Design` / `Proposed` / `Phương pháp`: **85**
     - `Conclusion` / `Limitation` / `Discussion` / `Future Work` / `Kết luận` / `Hạn chế`: **80**
     - `Introduction` / `Overview` / `Mở đầu`: **65**
     - `Related Work` / `Background` / `Literature` / `Tổng quan`: **45**
     - `Appendix` / `Supplementary`: **30**
     - Mặc định (không khớp tiêu đề rõ): **60** (ưu tiên nhẹ chunk đầu & giữa để không mất nội dung chính).
6. **`chunk_document_structured(...) -> list[StructuredChunk]`:**
   - Trả về danh sách `StructuredChunk(text, raw_body, section_path, priority, original_index, has_table)`:
     - Nếu số chunk sinh ra > `max_chunks` (mặc định `6` cho nguồn search/web; **`12` cho `uploaded_pdf`** cấu hình qua `PDF_MAX_CHUNKS` để PDF nền tảng dài giữ đủ ý chính & bảng số liệu): chọn `max_chunks` đoạn có `priority` cao nhất (phá hòa theo `original_index`), sau đó **sắp xếp lại đúng thứ tự xuất hiện ban đầu (`original_index`)**.
     - Gắn tiền tố ngữ cảnh chuẩn hóa vào `text` (dùng cho embedding & Qdrant payload):
       `[Source: <Title> (<Year>) | Section: <section_path>]\n<raw_body>` (nếu không có `year` hoặc `section_path` thì bỏ gọn phần rỗng).
   - **Tương thích tuyệt đối với `is_evidence_grounded_in_text`:** Vì tiền tố chỉ ghép ở đầu trước `raw_body`, mọi trích dẫn nguyên văn trong `raw_body` vẫn là chuỗi con hợp lệ 100% trong `chunk["text"]` và trong `documents[*]["content"]`.
7. **`extract_structural_preview(text: str, max_chars: int = 3000) -> str` (0 đồng API):**
   - Thay thế cách cắt cứng `[:1200]` ở `planner_node` cho PDF đính kèm: tái sử dụng `parse_markdown_sections` để rút gọn khung xương bài báo gồm **Title + toàn bộ Abstract + danh sách Heading các mục chính (`#`/`##`) + đoạn đầu Conclusion** (giới hạn `<= 3000` ký tự; fallback lấy đầu + cuối nếu PDF không có heading rõ ràng). Giúp Planner nắm trọn phương pháp, bộ dữ liệu và kết luận của PDF dài mà chỉ tốn ~750 token.

#### B. Tích hợp vào `QdrantService`, `reader_node`, `planner_node` & Upload-first trên Web UI
- **`backend/app/services/qdrant_service.py`:**
  - Cập nhật `ingest_document(..., year: int | None = None, max_chunks: int | None = None)` gọi `chunk_document_structured(...)` thay cho `_chunk_text(...)`.
  - Lưu thêm `section_path`, `section_priority`, `has_table` vào Qdrant payload (`PointStruct.payload`) để hỗ trợ debug và truy vết.
  - Giữ `_chunk_text` làm helper fallback/deprecated để không gãy bất kỳ unit test cũ nào gọi trực tiếp.
- **`backend/app/graph/nodes/reader.py` & `backend/app/config.py`:**
  - Truyền `year=source.year` vào `vector_db.ingest_document(...)` (với PDF upload lấy năm từ `pdf_res.metadata` nếu có) và truyền `max_chunks=settings.pdf_max_chunks` (mặc định `12`, cấu hình `PDF_MAX_CHUNKS` trong `.env`) cho nguồn `source_type="uploaded_pdf"`.
- **`backend/app/graph/nodes/planner.py`:**
  - Nâng cấp `_extract_uploaded_pdf_preview(...)` gọi `extract_structural_preview(parsed.full_text, max_chars=3000)` thay cho `parsed.full_text[:1200]`.
- **Đồng bộ Upload-first trên Web UI (`routes/research.py`, `upload_service.py`, `ResearchInput.tsx`):**
  - Cho phép `POST /api/v1/research/upload-pdf` nhận `session_id` tùy chọn (tiền tải lên trả `file_id` tạm) và bổ sung trường tùy chọn `uploaded_file_ids: list[str] = []` trong `POST /api/v1/research/start` (giữ nguyên tương thích ngược với luồng gửi `session_id` cũ).
  - Trên `ResearchInput.tsx`, tải file PDF lên **trước** rồi mới gọi `/start` kèm `uploaded_file_ids` → đảm bảo trên Web UI, `planner_node` đọc được ngay Structural Preview của PDF nền tảng từ vòng đầu tiên giống 100% chế độ CLI/Benchmark.

### 2.3. Kiểm thử cần viết (`backend/tests/unit/test_v1_1_chunking.py`)
1. Test `strip_references_section`: cắt sạch `## References` cuối bài, không cắt nhầm chữ "references" nằm giữa đoạn văn.
2. Test bảo vệ bảng Markdown: bảng ngắn giữ nguyên 1 khối; bảng dài > `chunk_size` tách ra nhiều chunk và **mọi chunk con đều có đủ 2 dòng header cột**.
3. Test ưu tiên mục `Results` trên bài báo giả lập 12 mục (~30,000 ký tự, `max_chunks=6` cho web và `max_chunks=12` cho `uploaded_pdf`): xác nhận `Abstract`, `Methodology`, `Experiments/Results` (có bảng), `Conclusion` đều được giữ lại thay vì bị cắt cụt ở mục 2–3; thứ tự chunk trả về vẫn tăng dần theo `original_index`.
4. Test tiền tố `[Source: ... | Section: ...]` xuất hiện đúng trong chunk text và `is_evidence_grounded_in_text` khớp 100% trích dẫn nguyên văn nằm trong `raw_body`.
5. Test `extract_structural_preview`: trích đủ `Abstract` + `Outline headings` + `Conclusion` trong `<= 3000` ký tự trên PDF dài nhiều tác giả, và test luồng upload-first gắn `uploaded_file_ids` vào `initial_state` trước khi `planner_node` chạy.

---

## 3. Khối `P3` — Input & Domain Guardrail (2 tầng) + Nâng cấp HITL 1 cho người dùng mới (`Mục 3 + 4`)

### 3.1. Vấn đề giải quyết
- **Lỗ hổng đầu vào:** Chưa chặn độ dài tối đa (`max_length`), chưa chặn chuỗi rác/tán gẫu/phi nghiên cứu, chưa sanitize delimiter (`<<<`/`>>>`) trên `question`, chưa rút gọn câu hỏi quá dài thành `normalized_topic`, và chưa có cơ chế phân loại/chặn đề tài ngoài CNTT (trong khi vẫn phải cho phép đề tài liên ngành CNTT như `TC05` PINNs y sinh hay `TC06` luật EU AI Act).
- **Trải nghiệm người mới ở HITL 1:** Người mới chưa biết về đề tài nhìn 3–5 dòng từ khóa tiếng Anh kỹ thuật sẽ không hiểu mục đích để duyệt/sửa; chưa có chế độ định hướng theo mục tiêu khảo sát, chưa có tùy chọn tự duyệt kế hoạch (`auto_approve_plan`), và chưa cho phép nhờ Planner đề xuất lại bằng ngôn ngữ tự nhiên (1 lượt có giới hạn).

### 3.2. Thiết kế kỹ thuật chi tiết

#### A. Tầng 1 — Tiền kiểm đầu vào xác định (0 đồng API: `content_safety.py`, `schemas.py`, `research.py`, `config.py`)
- **`backend/app/models/schemas.py` (`ResearchStartRequest`):**
  - Đặt giới hạn độ dài rõ ràng: `question: str = Field(min_length=5, max_length=2000)` (nếu cần nhập tài liệu dài hơn, UI hướng dẫn upload PDF <= 25 MB).
- **`backend/app/guardrails/content_safety.py`:**
  - Bổ sung `validate_research_query(query: str) -> str | None`:
    - Chặn chuỗi spam/lặp ký tự vô nghĩa (ví dụ toàn ký tự trùng, < 2 từ có nghĩa, tỷ lệ ký tự chữ/số quá thấp).
    - Gọi `check_content_safety(query)` kiểm tra nội dung độc hại.
  - Sanitize `question` bằng `sanitize_external_data(question)` trước khi đưa vào prompt Planner (chống phá khung `<<<RESEARCH_TOPIC_END>>>`).
- **`backend/app/config.py` & `backend/.env.example`:**
  - Thêm cờ cấu hình `strict_it_domain: bool = True` (`STRICT_IT_DOMAIN=true` trong `.env` — nếu `true` sẽ từ chối lịch sự đề tài `out_of_domain` trước khi tìm kiếm; nếu `false` sẽ hiện cảnh báo vàng ở HITL 1 để user tự quyết định).

#### B. Tầng 2 — Phân loại phạm vi + Chuẩn hóa đề tài trong 1 lần gọi Planner & Schema (`schemas.py`, `state.py`, `planner_v1.py`, `planner_v2.py`)
- **`PlannerResult` (`backend/app/prompts/planner_v1.py`):** Mở rộng thêm 3 trường có mặc định an toàn (tương thích ngược 100% với các test/FakeLLM cũ!):
  - `scope_status: Literal["in_scope", "interdisciplinary_it", "out_of_domain", "non_research"] = "in_scope"`
  - `scope_reason: str = ""` (1 câu ngắn bằng ngôn ngữ người dùng giải thích lý do phân loại)
  - `normalized_topic: str = ""` (tóm gọn đề tài dài thành tiêu đề nghiên cứu cô đọng `<= 200` ký tự để dùng chung ở `extractor` / `reflector` / `synthesizer`, tránh kéo nguyên đoạn văn 2,000 ký tự lặp lại qua mọi node!)
- **`ResearchSubQuestion`:** Thêm trường tùy chọn `rationale: str = ""` (mặc định rỗng để tương thích 100% test & golden runs cũ).
- **`ResearchStartRequest`:** Thêm 2 trường tùy chọn có mặc định an toàn:
  - `research_goal: Literal["overview", "technical", "critical"] = "technical"`
    - `overview`: Nhập môn & tổng quan dễ hiểu (ưu tiên khái niệm nền tảng, bản đồ phân loại, ứng dụng thực tế).
    - `technical`: So sánh kỹ thuật & benchmark chuyên sâu (mặc định — giữ nguyên hành vi `v1.0`).
    - `critical`: Phản biện, hạn chế, mâu thuẫn & khoảng trống nghiên cứu.
  - `auto_approve_plan: bool = False` (nếu `True`, `plan_approval_node` tự động duyệt mà không dừng `interrupt()` — trừ khi gặp cảnh báo `out_of_domain` ở chế độ `STRICT_IT_DOMAIN=false`).
- **`ResearchResumeRequest`:** Cho phép thêm `action = "replan"` (kèm `feedback: str` — ghi chú bằng ngôn ngữ tự nhiên để Planner lập lại kế hoạch) trong `HITL 1`.
- **`DeepResearchState`:** Thêm các trường:
  - `normalized_topic: str`
  - `scope_status: str` (`"in_scope" | "interdisciplinary_it" | "out_of_domain" | "non_research"`)
  - `scope_warning: str | None`
  - `research_goal: str` (`"overview" | "technical" | "critical"`)
  - `research_domain: str` (lưu `result.domain` từ `PlannerResult` thay vì vứt đi)
  - `auto_approve_plan: bool`
  - `plan_feedback: str | None`
  - `replan_count: int` (mặc định `0`, giới hạn cứng `max_replans = 1` để chống lặp vô hạn)

#### C. Planner & HITL 1 Node (`planner_v2.py`, `planner.py`, `plan_approval.py`, `edges.py`, `workflow.py`)
- **`backend/app/prompts/planner_v2.py`:**
  - Cập nhật `PLANNER_SYSTEM_PROMPT` & `build_planner_prompt(...)` nhận thêm `research_goal` và `plan_feedback`:
    - Chỉ thị phân loại chính xác `scope_status` (nhấn mạnh: đề tài liên ngành có ứng dụng AI/CNTT/phần cứng/chính sách AI như PINNs y sinh hay EU AI Act thuộc `interdisciplinary_it` → **CHO PHÉP**; chỉ đánh `non_research` với tán gẫu/giải trí/hỏi vặt và `out_of_domain` với đề tài hoàn toàn ngoài CNTT).
    - Sinh `normalized_topic` cô đọng `<= 200` ký tự khi đầu vào dài.
    - Chỉ thị `rationale` phải viết **bằng đúng ngôn ngữ của câu hỏi người dùng** (tiếng Việt rõ ràng nếu đề tài tiếng Việt; tiếng Anh nếu đề tài tiếng Anh), giải thích trong 1 câu ngắn gọn câu hỏi phụ này giúp trả lời khía cạnh nào cho người đọc.
    - Điều chỉnh phân bổ khía cạnh theo `research_goal` (`overview` vs `technical` vs `critical`).
    - Nếu có `plan_feedback` (từ `action="replan"`), bọc `<<<USER_PLAN_GUIDANCE_START>>>...<<<END>>>` để định hướng lại kế hoạch mới mà vẫn giữ cấu trúc 3–5 từ khóa chuẩn.
- **`backend/app/graph/nodes/planner.py`:**
  - Chạy `validate_research_query(question)` + `sanitize_external_data(question)` trước khi gọi LLM.
  - Xử lý `result.scope_status` ngay sau khi Planner trả về (trước khi sang HITL 1, **0 gọi Searcher/Qdrant**):
    - Nếu `non_research` → trả `status = "FAILED"` kèm lỗi rõ ràng `REJECTED_NON_RESEARCH: <scope_reason>`.
    - Nếu `out_of_domain` và `settings.strict_it_domain` là `True` → trả `status = "FAILED"` kèm `REJECTED_OUT_OF_DOMAIN: <scope_reason>`.
    - Nếu `out_of_domain` và `settings.strict_it_domain` là `False` → cho phép sang HITL 1 nhưng gắn `scope_warning = scope_reason`.
  - Giữ lại `rationale=sq.rationale` khi tạo `ResearchSubQuestion`, lưu `research_domain=result.domain` và `normalized_topic` (nếu có) vào state.
- **`backend/app/graph/nodes/plan_approval.py` (TUÂN THỦ RULE 2 — 0 LLM call):**
  - Nếu `state.get("auto_approve_plan")` là `True` **và không có `scope_warning`**: tự động trả `{"plan_approved": True, "status": "SEARCHING"}` không gọi `interrupt()`.
  - Đưa thêm `"domain"`, `"research_goal"`, `"scope_status"`, `"scope_warning"`, `"normalized_topic"`, `"replan_count"`, `"max_replans": 1` vào payload `interrupt()`.
  - Khi nhận `action == "replan"` (và `replan_count < 1`, `feedback` không rỗng): trả `{"plan_approved": False, "plan_feedback": feedback, "replan_count": replan_count + 1, "status": "PLANNING"}`.
  - Khi nhận `action == "modify"`: giữ lại `rationale` nếu client gửi lên.
- **`backend/app/graph/edges.py` & `workflow.py`:**
  - `route_after_plan_approval`: nếu `status == "PLANNING"` (từ `replan`) → route về `"planner"`; nếu `CANCELLED`/`FAILED` → `END`; còn lại → `"searcher"`.
  - Cập nhật mapping conditional edge của `plan_approval` trong `workflow.py` thêm `"planner": "planner"`.
- **`backend/app/services/session_runner.py` & `api/routes/research.py`:**
  - Gọi `validate_research_query(request.question)` ngay tại `POST /api/v1/research/start` (trả `422` tức thì cho spam/unsafe).
  - Truyền `research_goal` và `auto_approve_plan` từ `POST /api/v1/research/start` vào `initial_state`.
  - Ở `resume_session` (HITL 1): chấp nhận `action == "replan"` (validate `feedback` không rỗng → `422`; kiểm tra `replan_count >= 1` → `409 Conflict`).

#### D. Frontend (`frontend/src/types/research.ts`, `ResearchInput.tsx`, `ResearchProgress.tsx`)
- **`ResearchInput.tsx`:**
  - Thêm `maxLength={2000}` + bộ đếm ký tự (`0 / 2000`) cho `<textarea>` và gợi ý upload PDF nếu có tài liệu dài.
  - Thêm bộ chọn 3 thẻ nhỏ **"Mục tiêu khảo sát"**: *Nhập môn & Tổng quan (`overview`)* | *So sánh Kỹ thuật (`technical`, mặc định)* | *Phản biện & Khoảng trống (`critical`)*.
  - Thêm checkbox nhỏ: *"Tự động duyệt kế hoạch (bỏ qua bước dừng HITL 1)"* (`auto_approve_plan`).
- **`ResearchProgress.tsx` (Modal HITL 1):**
  - Hiển thị banner cảnh báo vàng nếu có `scope_warning` (đề tài ngoài CNTT ở chế độ `STRICT_IT_DOMAIN=false`).
  - Hiển thị badge `Lĩnh vực: <domain>`, `Mục tiêu: <research_goal>` và `normalized_topic` (nếu đề tài đầu vào dài đã được cô đọng).
  - Dưới mỗi ô từ khóa tìm kiếm, hiển thị dòng giải thích dễ hiểu **`rationale`** (kiểu *"💡 Mục đích: ..."*) giúp người mới đọc hiểu ngay kế hoạch mà không cần giải mã từ khóa tiếng Anh.
  - Thêm khu vực gập mở **"Chưa rõ cách sửa? Nhờ AI đề xuất lại theo hướng khác (tối đa 1 lần)"**: 1 ô nhập ghi chú ngắn bằng tiếng Việt tự nhiên + nút gửi `action="replan"` (tự khóa khi `replan_count >= 1`).

### 3.3. Kiểm thử cần viết (`backend/tests/unit/test_v1_1_hitl1.py`)
1. **Input Guardrail Tầng 1:** `POST /start` trả `422` với `question > 2000` ký tự, chuỗi spam lặp ký tự vô nghĩa, nội dung độc hại; kiểm tra `sanitize_external_data` vô hiệu hóa `<<<RESEARCH_TOPIC_END>>>` trong `question`.
2. **Scope & Domain Guardrail Tầng 2:** `non_research` bị chặn ngay tại `planner_node` (`FAILED`, 0 gọi Searcher); `out_of_domain` bị chặn khi `STRICT_IT_DOMAIN=True` và chuyển thành `scope_warning` ở HITL 1 khi `STRICT_IT_DOMAIN=False`; `interdisciplinary_it` (như PINNs y sinh, EU AI Act) đi qua bình thường; đề tài dài sinh `normalized_topic`.
3. `planner_node` giữ nguyên `rationale` và `research_domain` vào state; `plan_approval_node` đưa đủ chúng vào payload `interrupt()`.
4. `auto_approve_plan=True` bỏ qua `interrupt()` và đi thẳng sang `searcher` (nhưng vẫn dừng nếu có `scope_warning`).
5. Luồng `action="replan"` quay lại `planner` đúng 1 lần kèm `plan_feedback`, không gọi LLM trước `interrupt()`; lần `replan` thứ 2 bị `SessionRunner` từ chối với `409`.

---

## 4. Khối `P4` — Nâng cấp HITL 3 toàn diện (`Mục 5 + 6 + 7 + 8 Song ngữ ENG/VIE`)

### 4.1. Vấn đề giải quyết
- Chấm dứt thoái lui nội dung 16–28% và tốn gấp 3–4× token khi viết lại toàn bộ báo cáo cho yêu cầu sửa 1 mục (**Mục 5**).
- Chấm dứt lỗi *orphan references* / lệch metadata ở Mục 5 bằng tái dựng xác định bằng Python (**Mục 5**).
- Chấm dứt ghi đè mù không khôi phục được, chấm dứt sập `FAILED` mất bản nháp khi chạm budget lúc rewrite, bổ sung thanh `Audit Summary Bar` minh bạch chất lượng và bọc delimiter chống sycophancy (**Mục 6**).
- Giải quyết ngõ cụt khi feedback yêu cầu dữ liệu chưa có trong nguồn bằng **Bounded Targeted Re-Search** giới hạn cứng 1 mini-loop (**Mục 7**).
- Hỗ trợ báo cáo song ngữ **ENG / VIE** chủ động (khi nguồn Semantic Scholar / Tavily trộn cả Anh & Việt) bằng kết hợp **Phương án A** (chọn trước ngôn ngữ tổng hợp, chi phí \$0) + **Phương án B** (dịch chuyển đổi tức thì tại HITL 3 bảo vệ 100% `[^REF_X]` & bảng Markdown, có cache) + đảm bảo **font tiếng Việt UTF-8** khi xuất PDF trong Docker (**Mục 8**).

### 4.2. Thiết kế kỹ thuật chi tiết

#### A. Mục 5 — Module mới `backend/app/services/report_sections.py` (Surgical Section Editing + Deterministic References)
1. **`split_report_sections(markdown: str) -> ParsedReport`:**
   - Tách chuỗi Markdown thành:
     - `header_block`: dòng `# Title` (và preamble nếu có).
     - `sections`: `list[ReportSection(number, heading_line, title, body)]` cho các mục `## 1.` .. `## 5.` (khớp linh hoạt cả tiếng Việt và tiếng Anh: `## 1. Executive Summary` / `## 1. Tóm tắt Điều hành`, v.v.).
   - Chuẩn hóa ánh xạ tên mục từ checkbox UI (`REPORT_SECTION_OPTIONS`) sang chỉ số mục `1..4`.
2. **`build_deterministic_references(body_markdown: str, sources: list[SourceMetadata]) -> str`:**
   - Quét regex `\[\^(REF_[\w-]+)\]` theo **đúng thứ tự xuất hiện đầu tiên** trong Mục 1–4.
   - Tra metadata từ `sources` và sinh lại hoàn toàn Mục 5 (`## 5. Tài liệu Tham khảo` nếu báo cáo tiếng Việt, `## 5. References` nếu tiếng Anh) — chỉ liệt kê đúng các nguồn thực sự được trích dẫn trong thân bài (**0 orphan citations, 0 LLM tokens**).
3. **`reassemble_report(parsed: ParsedReport, updated_sections: dict[int, str], sources: list[SourceMetadata]) -> str`:**
   - Thay thế duy nhất các mục được sửa, **giữ nguyên từng ký tự (immutable)** các mục không được chọn, sau đó gắn Mục 5 mới từ `build_deterministic_references(...)`.
4. **Tích hợp vào `synthesizer_v2.py` & `synthesizer.py`:**
   - Thêm hàm `build_section_rewrite_prompt(...)` trong `synthesizer_v2.py`: chỉ yêu cầu LLM viết lại đúng mục được chọn (kèm tóm tắt 2–3 dòng ngữ cảnh các mục bị khóa để tránh lệch mạch văn *seam incoherence*), bắt buộc giữ nguyên các thẻ `[^REF_X]` từ `RETRIEVED FINDINGS`.
   - Trong `synthesizer.py`:
     - Nếu `user_feedback` có giá trị **và** `rewrite_sections` không rỗng **và** `previous_draft` tách được thành các mục `1..4` hợp lệ → chạy chế độ **Surgical Section Rewrite** → ghép bằng `reassemble_report(...)` → chạy `audit_report_citations(...)` + `build_deterministic_references(...)`.
     - Nếu `rewrite_sections` rỗng (user muốn sửa tổng thể) hoặc báo cáo cũ không khớp cấu trúc 5 mục → chạy full rewrite như cũ nhưng vẫn áp dụng `build_deterministic_references(...)` ở cuối!

#### B. Mục 6 — Draft History, Rollback, Graceful Budget Fallback, Audit Summary Bar & Anti-Sycophancy
1. **State (`backend/app/graph/state.py`):**
   - Thêm `draft_history: list[dict[str, Any]]` — mỗi phần tử:
     ```python
     {
       "version": int,             # 0 (gốc), 1 (rewrite #1), 2 (rewrite #2)
       "markdown": str,
       "citation_audit": dict,
       "coverage_score": float,
       "feedback": str | None,
       "sections": list[str],
       "mode": str,                # "initial" | "rewrite_only" | "re_search"
       "created_at": str,
     }
     ```
2. **Graceful Budget Fallback trong `synthesizer.py`:**
   - Khi đang chạy rewrite (`bool(previous_draft)`) mà gặp `BudgetExhaustedError` (hoặc lỗi LLM sau retry) ở bước `generate_text` hay `repair_pass`:
     - **KHÔNG** chuyển phiên sang `FAILED` và không xóa `previous_draft`.
     - Giữ nguyên `report_draft = previous_draft`, ghi cảnh báo rõ ràng vào `errors` (và trường `rewrite_warning`), trả về `status = "WAITING_REPORT_APPROVAL"` để người dùng vẫn duyệt và xuất được bản nháp hợp lệ trước đó!
   - Trước khi chạy `repair_pass`, kiểm tra ngân sách còn dư (`remaining_tokens >= 8_000`); nếu không đủ, dùng bước cắt câu thiếu nguồn xác định (`prune_uncited`) thay vì gọi thêm LLM gây tràn budget.
3. **Bọc delimiter chống Sycophancy & Injection trong `synthesizer_v2.py`:**
   - Cho `user_feedback` đi qua `sanitize_external_data(user_feedback)` và bọc:
     ```text
     <<<REVIEWER_FEEDBACK_START>>>
     {sanitized_feedback}
     <<<REVIEWER_FEEDBACK_END>>>
     ```
   - Kèm chỉ thị cứng: *Nếu phản hồi yêu cầu số liệu/tài liệu không tồn tại trong `RETRIEVED FINDINGS`, TUYỆT ĐỐI không bịa thêm từ trí nhớ; chỉ cải thiện phần có dữ liệu và ghi chú rõ điểm thiếu nguồn trong báo cáo.*
4. **Payload & Rollback trong `report_review.py` + `session_runner.py`:**
   - Đưa `coverage_score`, `citation_audit`, `draft_history`, `rewrite_warning`, `remaining_tokens` vào payload `interrupt()` của `WAITING_REPORT_APPROVAL`.
   - Khi `action == "approve"` kèm tùy chọn `selected_version: int | None`: nếu user chọn khôi phục phiên bản cũ (ví dụ `version = 0` trong `draft_history`), lấy đúng bản `markdown` & `citation_audit` của phiên bản đó làm `final_report`!
5. **UI Modal HITL 3 (`frontend/src/pages/ResearchProgress.tsx`):**
   - **Audit Summary Bar** ở đầu modal: hiển thị `Độ phủ: XX%`, `Trích dẫn hợp lệ: X`, `Link hỏng đã lọc: Y`, `Câu thiếu nguồn đã xử lý: Z`, kèm cảnh báo màu vàng nếu có `rewrite_warning`.
   - **Bộ chuyển phiên bản (`Bản gốc v0`, `Bản sửa v1`, `Bản sửa v2`)** + nút bật/tắt **"Xem thay đổi so với bản trước"** (diff theo đoạn/dòng chạy hoàn toàn phía client bằng thuật toán LCS gọn nhẹ, không thêm thư viện nặng). Nút *"Phê duyệt & Xuất bản"* gửi kèm `selected_version` đang xem!
   - Tự động reset `rewriteFeedback`, `rewriteSections`, `showRewriteBox` mỗi khi `pendingInterrupt.rewrite_count` thay đổi (sửa sạch lỗi UI dính state cũ).

#### C. Mục 7 — Bounded Targeted Re-Search từ HITL 3 (Giới hạn cứng 1 Mini-Loop, Tuân thủ Rule 2)

```mermaid
flowchart LR
    RR["report_review (HITL 3)"] -->|"approve / cancel"| END((END))
    RR -->|"rewrite_only (rewrite < 2)"| SYN[synthesizer]
    RR -->|"re_search (rewrite < 2 & budget ok)"| SEA["searcher (cap: <=2 queries, <=3 sources)"]
    SEA --> SC["source_curation (auto-pass targeted)"]
    SC --> RDR["reader (cap: <=3 new docs)"]
    RDR --> EXT["extractor (targeted gaps only)"]
    EXT --> KGB[kg_builder]
    KGB --> REF["reflector (re-score only)"]
    REF -->|"targeted_re_search_active=True (ALWAYS)"| SYN
    SYN --> RR
```

1. **State & API Contract:**
   - Thêm vào `DeepResearchState`:
     - `targeted_re_search_active: bool` (mặc định `False`)
     - `targeted_re_search_queries: list[str]` (tối đa 2 query)
   - Trong `ResearchResumeRequest` (`schemas.py` & `research.py` & `session_runner.py`):
     - Thêm trường tùy chọn `rewrite_mode: Literal["rewrite_only", "re_search"] = "rewrite_only"` (mặc định `"rewrite_only"` → tương thích ngược 100%!).
     - Validate ngân sách trước khi cho phép `re_search`: nếu `token_budget - tokens_used < 20_000` → trả `409 Conflict` thông báo ngân sách không đủ để tìm thêm nguồn mới, gợi ý chọn `rewrite_only` hoặc duyệt bản hiện tại.
2. **Logic không gọi LLM trong `report_review.py` (Rule 2):**
   - Khi `action == "rewrite"` và `rewrite_mode == "re_search"` (và `rewrite_count < max_rewrites`):
     - Tách gọn `feedback` (kèm tên đề tài gốc để neo thực thể) thành 1 `KnowledgeGap` `academic` + 1 `KnowledgeGap` `web` (tối đa 2 query, loại bỏ từ thừa bằng helper xác định — 0 LLM call trong HITL node!).
     - Trả về `{"targeted_re_search_active": True, "knowledge_gaps": targeted_gaps, "review_feedback": feedback, "rewrite_sections": sections, "rewrite_count": rewrite_count + 1, "report_approved": False, "status": "SEARCHING"}`.
3. **Cơ chế khóa biên cứng (Bounding Safeguards):**
   - **`edges.py` & `workflow.py`:**
     - `route_after_report_review`: nếu `status == "SEARCHING"` và `targeted_re_search_active` là `True` → trả `"searcher"` (bổ sung `"searcher": "searcher"` vào conditional edge của `report_review` trong `workflow.py`).
     - `should_continue`: nếu `targeted_re_search_active` là `True` → **LUÔN** trả `"synthesizer"` (chặn tuyệt đối không cho tạo vòng lặp tìm kiếm thứ 2!).
   - **`searcher.py`:** Khi `targeted_re_search_active` là `True`, chỉ chạy tối đa **2 query** trong `knowledge_gaps` và giới hạn nhận tối đa **3 nguồn mới** chưa trùng URL/DOI.
   - **`source_curation.py`:** Khi `targeted_re_search_active` là `True`, tự động thêm các `source_id` mới vào `approved_source_ids` và chuyển thẳng sang `"READING"` (không làm phiền user dừng lại HITL 2 lần nữa giữa lúc rewrite).
   - **`reader.py`:** Khi `targeted_re_search_active` là `True`, chỉ đọc các nguồn mới chưa nằm trong `already_read_ids`, giới hạn cứng tối đa **3 tài liệu mới** (tạm bỏ qua `max_documents_to_read` đã chạm từ vòng trước nhưng khóa chặt trần `<= 3` doc mới).
   - **`extractor.py`:** Vì `knowledge_gaps` đã được đặt bằng các gap mục tiêu, `extractor_node` tự động chỉ trích xuất trên đúng `knowledge_gaps` mới đó.
   - **`synthesizer.py`:** Dùng toàn bộ `findings` (cũ + mới vừa bổ sung) để sửa báo cáo (hỗ trợ cả Surgical Section Rewrite), rồi **tắt cờ `targeted_re_search_active = False`** trước khi quay lại `report_review`.
4. **Frontend UI (`ResearchProgress.tsx`):**
   - Trong hộp `showRewriteBox` của Modal HITL 3, thêm 2 nút radio gọn:
     - `✍️ Chỉ viết lại từ nguồn hiện có` (`rewrite_only`, mặc định — nhanh, ít token).
     - `🔎 Tìm thêm nguồn mới & bổ sung vào báo cáo` (`re_search` — tự động disable kèm tooltip nếu ngân sách còn lại `< 20,000` token).

#### D. Mục 8 — Hỗ trợ Song ngữ Báo cáo `ENG / VIE` (Kết hợp Phương án A + B, tuân thủ Rule 1 & Rule 2)

> **Nguyên tắc nền:** Tuyệt đối **KHÔNG dịch** chunk/tài liệu gốc trước khi nạp Qdrant hay trước `extractor_node` (giữ nguyên văn `evidence` để `is_evidence_grounded_in_text()` đạt 100%, tận dụng năng lực đa ngôn ngữ của `gemini-embedding-001`).

1. **Phương án A — Native Cross-Lingual Synthesis (Chi phí thêm = \$0):**
   - **`ResearchStartRequest` (`schemas.py`) & `DeepResearchState` (`state.py`):** Thêm `output_language: Literal["auto", "vi", "en"] = "auto"` (mặc định `"auto"` = khớp ngôn ngữ đề tài).
   - **`synthesizer_v2.py` & `synthesizer.py`:** Truyền `output_language` vào `build_synthesizer_prompt(...)`:
     - `"vi"`: Tổng hợp toàn bộ 5 mục bằng tiếng Việt học thuật chuẩn (`## 1. Tóm tắt Điều hành`..`## 5. Tài liệu Tham khảo`), giữ nguyên thuật ngữ CNTT quốc tế (`Transformer`, `RAG`, `Latency`, `F1-score`) và giữ nguyên tên bài báo gốc ở Mục 5.
     - `"en"`: Tổng hợp toàn bộ 5 mục bằng tiếng Anh học thuật chuẩn (`## 1. Executive Summary`..`## 5. References`), kể cả khi nguồn gốc có tài liệu tiếng Việt.
     - Truyền tham số `language` xuống `build_deterministic_references(body, sources, language=...)` để tiêu đề Mục 5 khớp đúng ngôn ngữ đầu ra.
   - **Frontend (`ResearchInput.tsx`):** Thêm bộ chọn 3 nút nhỏ **"Ngôn ngữ báo cáo"**: `Tự động` (`auto`) | `Tiếng Việt` (`vi`) | `English` (`en`).

2. **Phương án B — On-Demand Protected-Token Translation tại HITL 3 (~`\$0.011`/lần, có cache, 0 vi phạm Rule 2):**
   - **Module mới / hàm trong `backend/app/services/report_sections.py` (hoặc `translation_service.py`):**
     - `translate_report_preserving_citations(markdown, sources, target_language, llm, budget) -> TranslationResult`:
       1. Tách Mục 1–4 (`body`) khỏi Mục 5 (`References`) bằng `split_report_sections()` — **KHÔNG gửi Mục 5 cho LLM dịch** (tiết kiệm ~20% token và giữ nguyên tên bài báo/tác giả gốc).
       2. Gọi `llm_service.generate_text(..., temperature=0.1, budget=budget)` dịch Mục 1–4 sang `target_language` (`"vi"` hoặc `"en"`) với chỉ thị **Protected-Token**: khóa nguyên văn 100% thẻ `[^REF_X]`, số liệu, đơn vị, tên mô hình/framework và cấu trúc bảng Markdown `|...|`.
       3. **Citation Bijection Verification:** So khớp tập thẻ `[^REF_X]` trích ra từ bản gốc và bản dịch — nếu phát hiện thiếu/thừa/biến dạng thẻ `[^REF_X]` thì chạy lại `audit_report_citations()` và cảnh báo rõ ràng (không cho lọt thẻ hỏng).
       4. Tái dựng Mục 5 bằng `build_deterministic_references(translated_body, sources, language=target_language)`.
   - **API & Cache (không replay `interrupt()` — tuân thủ tuyệt đối Rule 2):**
     - Thêm endpoint `POST /api/v1/research/{session_id}/translate` (request: `{target_language: "vi" | "en", version?: int}`) trong `api/routes/research.py` và `SessionRunner.translate_report(...)`:
       - Cho phép gọi ngay khi phiên đang dừng ở **`WAITING_REPORT_APPROVAL` (HITL 3)** lẫn khi đã **`COMPLETED`** (tại màn hình `ReportView`).
       - Lưu cache theo khóa `f"v{version}_{target_language}"` trong `record.translated_drafts` (và sync vào `draft_history` / PostgreSQL khi chốt) → bấm chuyển qua lại `VIE` ↔ `ENG` tức thì, **không gọi API lần 2**.
       - Kiểm tra ngân sách còn dư (`>= 8,000` tokens) trước khi gọi LLM; nếu không đủ trả `409 Conflict` kèm thông báo rõ ràng.
     - Khi user bấm **"Phê duyệt & Xuất bản"** ở HITL 3 (`POST /resume`, `action="approve"`), hỗ trợ truyền thêm `selected_language: "vi" | "en"` (cùng `selected_version`) để `report_review_node` lấy đúng bản nháp ngôn ngữ người dùng chọn từ `translated_drafts` làm `final_report` (**0 LLM call trong `report_review_node`**).
   - **Frontend (`ResearchProgress.tsx` Modal HITL 3 & `ReportView.tsx`):**
     - Thêm nút chuyển ngôn ngữ **`🇻🇳 Tiếng Việt` | `🇬🇧 English`** ngay trên thanh công cụ của Modal HITL 3 (trước khi duyệt/xuất file) và trên `ReportView`. Khi user đổi ngôn ngữ chưa có trong cache, hiện spinner nhẹ *"Đang dịch báo cáo & kiểm định trích dẫn..."*, sau đó hiển thị ngay bản đã dịch và giữ nguyên bộ xuất `.md` / `.pdf` / `.bib` theo đúng bản đang xem.

3. **Bảo đảm Font Tiếng Việt UTF-8 khi xuất PDF trong Docker Linux:**
   - **`backend/Dockerfile`:** Cài thêm gói `fonts-dejavu-core` (~2 MB) cùng `curl libpq5` trong lệnh `apt-get install`.
   - **`backend/app/services/export_service.py`:** Cập nhật CSS trong `markdown_to_html()` dùng `font-family: "DejaVu Sans", "Noto Sans", sans-serif;` (và truyền `pymupdf.Archive` tìm thư mục font hệ thống nếu cần) + kiểm tra unit test xuất PDF có dấu tiếng Việt đầy đủ (`ă, â, đ, ê, ô, ơ, ư, ế, ệ, ữ`) không bị lỗi ký tự.

### 4.3. Kiểm thử cần viết (`backend/tests/unit/test_v1_1_hitl3.py`)
1. **Surgical Section Editing:** Chọn sửa chỉ Mục 3 → kiểm tra Mục 1, 2, 4 giữ nguyên từng ký tự, Mục 3 được cập nhật, Mục 5 được tái dựng đúng bằng Python và không còn `[^REF_X]` mồ côi.
2. **Draft History & Rollback:** Chạy `v0 → rewrite → v1` rồi duyệt `action="approve", selected_version=0` → xác nhận `final_report` bằng chính xác `v0`.
3. **Graceful Budget Fallback:** Giả lập `BudgetExhaustedError` ở lượt rewrite #2 → xác nhận phiên **không rơi vào `FAILED`**, vẫn giữ nguyên bản `v1` và quay lại `WAITING_REPORT_APPROVAL` kèm cảnh báo.
4. **Audit Summary Bar & Delimiter:** Kiểm tra payload `interrupt()` có đủ `coverage_score`, `citation_audit`, `draft_history`; kiểm tra `user_feedback` được bọc `<<<REVIEWER_FEEDBACK_START>>>`.
5. **Bounded Targeted Re-Search:** Chạy đồ thị mock hoàn chỉnh `HITL 3 (rewrite_mode="re_search") → searcher (<= 3 sources) → source_curation (auto-pass) → reader (<= 3 docs) → extractor → kg_builder → reflector → synthesizer (clears flag) → HITL 3` xác nhận **chỉ chạy đúng 1 mini-loop**, không lặp vô hạn, có nguồn mới được đưa vào báo cáo, và trả `409` nếu ngân sách còn lại `< 20,000` token.
6. **Song ngữ ENG / VIE (Phương án A + B) & PDF tiếng Việt:**
   - `output_language="en"` và `"vi"` truyền đúng chỉ thị vào `synthesizer_v2` và sinh tiêu đề Mục 5 khớp ngôn ngữ.
   - `POST /api/v1/research/{id}/translate` dịch Mục 1–4, **không gửi Mục 5 cho LLM**, kiểm chứng 100% thẻ `[^REF_X]` bảo toàn trước/sau dịch, trả kết quả từ cache ở lần gọi thứ 2 (0 gọi LLM lặp), trả `409` nếu ngân sách dư `< 8,000` token, và `action="approve"` với `selected_language` chốt đúng bản ngôn ngữ đã chọn.
   - `render_markdown_to_pdf_bytes()` xuất PDF tiếng Việt có dấu hợp lệ (magic bytes `%PDF-`, trích text lại bằng `pymupdf` vẫn giữ nguyên chữ tiếng Việt có dấu).

---

## 5. Khối `P5` — Cổng chất lượng, Đồng bộ tài liệu & Phát hành `v1.1`

### 5.1. Danh sách tệp dự kiến tạo mới / chỉnh sửa

| Thao tác | Tệp | Khối |
|---|---|---|
| **Commit sẵn** | `docker-compose.prod.yml`, `frontend/Dockerfile` | P1 |
| **Tạo mới** | `backend/app/services/chunking.py` | P2 |
| **Tạo mới** | `backend/app/services/report_sections.py` | P4 |
| **Tạo mới** | `backend/tests/unit/test_v1_1_chunking.py`, `test_v1_1_hitl1.py`, `test_v1_1_hitl3.py` | P2, P3, P4 |
| **Chỉnh sửa (Backend)** | `Dockerfile` (thêm `fonts-dejavu-core`), `config.py`, `content_safety.py`, `export_service.py`, `qdrant_service.py`, `reader.py`, `schemas.py`, `state.py`, `planner_v1.py`, `planner_v2.py`, `planner.py`, `plan_approval.py`, `searcher.py`, `source_curation.py`, `synthesizer_v2.py`, `synthesizer.py`, `report_review.py`, `edges.py`, `workflow.py`, `session_runner.py`, `api/routes/research.py` | P2, P3, P4 |
| **Chỉnh sửa (Frontend)** | `frontend/src/types/research.ts`, `frontend/src/services/api.ts`, `frontend/src/pages/ResearchInput.tsx`, `frontend/src/pages/ResearchProgress.tsx`, `frontend/src/pages/ReportView.tsx`, `frontend/src/App.css` (hoặc stylesheet tương ứng) | P3, P4 |
| **Đồng bộ tài liệu & E2E** | `docs/spec/00_overview.md`, `docs/spec/01_use_cases.md`, `docs/spec/02_data_and_api.md`, `docs/openapi.json`, `docs/HANDOFF.md`, `docs/plan.md`, `README.md`, `backend/tests/e2e/test_research_e2e.py` (thêm kiểm tra UI mới không phá 4 test cũ) | P5 |

### 5.2. Thứ tự thực thi & Cổng kiểm chứng bắt buộc (Quality Gates)
1. **Bước 1 (`P1`):** Commit & push 2 bản vá Docker prod.
2. **Bước 2 (`P2`):** Cài đặt `chunking.py` + nối `qdrant_service.py` / `reader.py` + chạy `test_v1_1_chunking.py`.
3. **Bước 3 (`P3`):** Cài đặt nâng cấp HITL 1 (backend + frontend) + chạy `test_v1_1_hitl1.py`.
4. **Bước 4 (`P4`):** Cài đặt nâng cấp HITL 3 (`report_sections.py`, `draft_history`, rollback, budget fallback, audit bar, bounded `re_search`, frontend UI) + chạy `test_v1_1_hitl3.py`.
5. **Bước 5 (`P5`):**
   - `cd backend; .\.venv\Scripts\ruff check . ..\scripts` → **0 errors**
   - `cd backend; .\.venv\Scripts\mypy app ..\scripts` → **0 errors**
   - `cd backend; .\.venv\Scripts\pytest -m "not integration and not e2e"` → **100% PASS** (124 test cũ + ~15–18 test mới)
   - `cd backend; .\.venv\Scripts\pytest -m e2e` → **100% PASS**
   - `cd frontend; npm.cmd run build; npm.cmd run lint` → **PASS, 0 errors**
   - Xuất lại `docs/openapi.json` khớp API mới.
   - Rebuild kiểm chứng `docker compose -f docker-compose.prod.yml --env-file backend/.env up -d --build --wait` → 5/5 container `healthy`.
   - *(Tùy chọn theo Rule 8)*: Chạy A/B mini-check trên 2–3 TC tiêu biểu (`TC07` PDF + `TC09` bảng datasheet + `TC01`) nếu bạn muốn có số liệu thực đo minh chứng tác động của `v1.1` so với `v1.0` trong báo cáo/slide.
   - Commit toàn bộ và gắn tag phát hành **`v1.1`**.
