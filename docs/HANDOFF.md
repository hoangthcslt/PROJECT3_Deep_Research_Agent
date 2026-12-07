# Project Handoff — Mowsis Deep Research Agent

> **Đọc file này trước tiên khi bắt đầu phiên làm việc mới.** Tài liệu tóm tắt ngắn gọn hiện trạng thực tế của dự án để coding agent nắm ngay vị trí hiện tại, các thành phần đã hoàn thành, cổng chất lượng hiện có và bước tiếp theo cần làm.

## 1. Hiện trạng tổng quan
- **Nhánh chính:** `main` (đồng bộ với `origin/main`).
- **Mốc hiện tại:** **Đã hoàn thành trọn vẹn Tuần 3 (`W3-0`..`W3-8`), Tuần 4 (`W4-1`..`W4-10`), lõi Tuần 5 (`W5-1`..`W5-5`, `W5-7`, `W5-8`), Hardening Tuần 7 (9 lỗi Nhóm A/B/C), và Đánh giá thực nghiệm Khối 1 (`W6-1`, `W6-2`, `W6-4`, `W6-5`, `W6-6`; `W6-3` bỏ qua theo quyết định người dùng).**
- **Giai đoạn tiếp theo:** Bắt đầu **Khối 2 — Đóng gói & bảo vệ (`W7-1` → `W7-6`)**: `docker-compose.prod.yml`, đồng bộ tài liệu/README/OpenAPI/UML, rà soát bảo mật cuối, chế độ demo offline từ 3 golden runs đã ghi, hoàn thiện báo cáo/slide/video và gắn tag `v1.0`.
- **Hạng mục tạm gác có chủ đích:**
  - `W5-6` (Google OAuth2 & UC-13 Phản hồi nguồn): trong `docs/plan.md` ghi rõ *"mở rộng, làm nếu đủ thời gian"*, tạm để sau để ưu tiên benchmark `W6-1`..`W6-6`.

## 2. Thứ tự tài liệu gốc (Source of Truth)
1. `AGENTS.md` — quy tắc bắt buộc (No Citation No Claim, HITL node riêng, không hardcode secret/path, gọi LLM qua `llm_service`, unit test không mạng).
2. `docs/spec/00_overview.md`, `01_use_cases.md`, `02_data_and_api.md`, `03_changes_from_old_report.md` — đặc tả hiện hành.
3. `docs/plan.md` — danh sách task `W3-0`..`W7-6`, DoD và nhật ký tiến độ mục E.
4. *(Bỏ qua)* `docs/BAO_CAO_TIEN_DO.md` và `docs/overview.md` là tài liệu cũ, không dùng làm căn cứ.

## 3. Bản đồ các thành phần đã hoàn thiện

### Backend (`backend/app/`)
| Thành phần | Tệp chính | Trạng thái & Ghi chú |
|---|---|---|
| **Config & Budget** | `config.py`, `models/budget.py`, `models/schemas.py` | Đọc từ `.env` (không hardcode mật khẩu); `SessionBudget` cứng: 150k token, 3 vòng lặp, 2 lượt viết lại, timeout 300s (`BudgetExhaustedError`); soft caps cho Tavily/Scholar/Doc read (quyết định Q6). |
| **PostgreSQL & Checkpointer** | `db/models.py`, `db/enums.py`, `db/session.py`, `db/repository.py`, `alembic/` | 6 bảng ORM chuẩn Spec 02 + `SessionStatus` 13 trạng thái; Alembic head `4271e8de0b34`; `AsyncPostgresSaver` nối trong `main.py` lifespan + `ResearchRepository` lưu `research_sessions`/`sources`/`final_reports` & khôi phục sau restart; script `scripts/reset_db.py`. |
| **LLM & Embedding** | `services/llm_service.py`, `services/embedding_service.py` | Dùng thẳng SDK `google-genai` v1beta (quyết định Q8): structured JSON output (`response_schema`), retry tenacity, đếm token từ `usage_metadata`, embedding `gemini-embedding-001` 768 chiều (batch <= 100, không fallback vector 0). |
| **Qdrant & Neo4j** | `services/qdrant_service.py`, `services/neo4j_service.py` | Qdrant 768d cosine dùng `query_points`, luôn lọc `session_id`. Neo4j pluggable qua `ENABLE_NEO4J`, hỗ trợ Aura Cloud, `MERGE` idempotent với ràng buộc kép `(session_id, ref_id)` và `author_id`. |
| **5 Tools lõi** | `tools/search_papers.py`, `search_web.py`, `cache.py`, `read_url.py`, `parse_pdf.py`, `extract_findings.py` | Semantic Scholar dùng header `x-api-key`, `aiolimiter` 1.2s (< 1 req/s theo khuyến cáo của AI2), cache SQLite 7 ngày; Tavily async; `read_url` chặn SSRF kể cả redirect (<= 5MB, 15s); `parse_pdf` (`pymupdf4llm`) giữ bảng Markdown & cảnh báo scan PDF; `extract_findings` (prompt `prompts/extract_findings_v1.py`) đối soát chuỗi `evidence` trong văn bản gốc. |
| **LangGraph 10 Nodes & Guardrails** | `graph/state.py`, `workflow.py`, `edges.py`, `graph/nodes/*`, `guardrails/citation_guard.py`, `content_safety.py`, `services/audit_logger.py` | 7 node xử lý + 3 node HITL độc lập (`plan_approval`, `source_curation`, `report_review`) tuân thủ Quy tắc 2. Reflector (`prompts/reflector_v1.py`) chấm từng câu hỏi phụ, tính trung bình `coverage_score` (ngưỡng 0.75). Citation Guard lọc trích dẫn ảo giác, kiểm tra link HEAD+GET/DOI. PDF upload sau `/start` được đưa vào `user_uploaded_files` tại `plan_approval` và gắn `REF_PDF_X` tại `reader`. |
| **Web API, WS, Upload, Export** | `services/session_runner.py`, `api/websocket.py`, `services/upload_service.py`, `services/export_service.py`, `api/routes/{research,export,graph}.py` | Chạy LangGraph nền không chặn, `resume` idempotent (404/409/422); WS `v1` có bộ đệm 500 sự kiện & replay `?last_event_id=N`; upload PDF kiểm tra chữ ký `%PDF-`, MIME, <= 25 MB, lưu tại `backend/.data/uploads/`; export `.md`, `.pdf` (PyMuPDF Story UTF-8), `.bib` (`@article`/`@misc`); graph trả `{enabled:false}` khi tắt Neo4j và `503` khi lỗi. |

### Frontend (`frontend/src/`)
- `types/research.ts`, `services/api.ts`, `hooks/useResearchWebSocket.ts` (v1 envelope, auto-reconnect + `last_event_id` replay, nạp lại trạng thái khi reload trang).
- 4 màn hình hoàn chỉnh: `ResearchInput.tsx` (độ sâu, khoảng năm, upload PDF <= 25 MB, URL), `ResearchProgress.tsx` (stepper 6 bước, thanh ngân sách token, 3 modal HITL 1/2/3), `ReportView.tsx` (mục lục, thẻ `[REF_X]` mở Citation Popover, tải `.md`/`.pdf`/`.bib`), `KnowledgeGraph.tsx` (lọc nút/cạnh an toàn, zoom, drawer chi tiết nút + láng giềng, thông báo pluggable khi tắt Neo4j).

### Scripts tiện ích (`scripts/`)
- `scripts/check_env.py` — smoke test 8 dịch vụ (`.env`, Gemini LLM, Embedding 768d, Tavily, Semantic Scholar, Postgres, Qdrant, Neo4j).
- `scripts/run_research_cli.py` — chạy nghiên cứu tương tác qua terminal đủ 3 HITL hoặc `--no-hitl` cho benchmark tự động.
- `scripts/run_demo_backend.py` — chạy FastAPI + LangGraph bằng `FakeLLM` xác định trên cổng 8000 (không cần API key/Docker) để UAT UI hoặc chạy E2E.
- `scripts/reset_db.py` — reset bảng PostgreSQL + `alembic upgrade head` + `PostgresSaver.setup()`.

## 4. Cổng chất lượng đã xác nhận (mốc handoff)
- **Backend Unit Tests:** `120 passed, 15 deselected` (`cd backend; .\.venv\Scripts\pytest -m "not integration and not e2e"`) — chạy 100% offline, chặn socket ngoại vi trong `conftest.py` (gồm 11 test hồi quy `test_audit_remediations.py` + 8 test `test_evaluation_w6.py` cho benchmark, Claude Judge, calibration, PDF fixtures, fallback 429 và SQLite embedding cache).
- **Playwright Browser E2E Tests:** `4 passed, 123 deselected` (`cd backend; .\.venv\Scripts\pytest -m e2e`) — chạy Chromium headless với `scripts/run_demo_backend.py` + Vite frontend (luồng thành công, hủy, viết lại 2/2, reload), đã cấu hình job `e2e-playwright` trong `.github/workflows/ci.yml` và tài liệu UAT thủ công `docs/uat_checklist.md`.
- **Ruff Linter:** `0 errors` (`cd backend; .\.venv\Scripts\ruff check . ..\scripts`).
- **Mypy Type Check:** `0 errors` trên **75 tệp nguồn** (`cd backend; .\.venv\Scripts\mypy app ..\scripts`), đã gỡ sạch 100% ngoại lệ nợ kỹ thuật trong `backend/pyproject.toml`.
- **Frontend Build:** `tsc -b && vite build` **PASSED** (0 lỗi TypeScript).
- **Thực nghiệm Khối 1 (`W6-1`..`W6-6`):** `evaluation/W6_EVALUATION_REPORT.md` & `evaluation/benchmark_summary.md` — 30/30 lượt benchmark chính thức (`benchmark_results.json`), 30 nhãn tay hiệu chỉnh Claude Judge (`calibration_report.json`), 15/15 lượt Ablation (`ablation_*.json`), 3 golden runs (`backend/tests/fixtures/golden_runs/`).
- **Báo cáo tuần & ảnh minh chứng:** `report/weekly/bao_cao_tuan_3_4.md` + `report/weekly/images/`, `report/weekly/bao_cao_tuan_6.md` + `report/weekly/images_week5/` (7 ảnh), và `report/weekly/bao_cao_tuan_7.md` + `report/weekly/images_week7/` (5 ảnh).

## 5. Lưu ý môi trường cục bộ (Windows / PowerShell)
- **Python venv:** `backend\.venv\Scripts\python.exe` (Python 3.11).
- **Tệp bí mật:** `backend/.env` (được `.gitignore` chặn) đã có đủ `GOOGLE_API_KEY`, `TAVILY_API_KEY`, `SEMANTIC_SCHOLAR_API_KEY`, `POSTGRES_*`, và thông tin Neo4j Aura Cloud.
- **Khởi động DB trước khi chạy thật / benchmark:**
  ```powershell
  docker compose --env-file backend/.env up -d postgres qdrant
  backend\.venv\Scripts\python scripts/check_env.py
  ```
  *(Lưu ý: `docker-compose.yml` dùng `postgres:15-alpine`; gói Neo4j Aura Free có thể tự tạm dừng sau ~72h không hoạt động — cần bấm Resume trên Aura Console nếu `check_env.py` báo `ServiceUnavailable`.)*
- **Chạy chế độ demo UI không cần DB/API:**
  ```powershell
  backend\.venv\Scripts\python scripts/run_demo_backend.py
  # Terminal 2:
  cd frontend; npm.cmd run dev
  ```

## 6. Việc cần làm ngay ở phiên tiếp theo (Tuần 7 / Khối 2: `W7-1` → `W7-6`)
1. **`W7-1`:** Viết `docker-compose.prod.yml` + `backend/Dockerfile` + `frontend/Dockerfile` (Nginx reverse proxy) + tự chạy Alembic migration khi khởi động + kiểm tra `.env.example` đầy đủ.
2. **`W7-2`:** Cập nhật `README.md`, kiểm tra OpenAPI docs, đồng bộ tài liệu/sơ đồ `uml/` với mã nguồn thực tế (`v2` prompts, multi-provider Gemini/Claude, SQLite caching).
3. **`W7-3`:** Rà soát bảo mật cuối (quét bí mật, `pip-audit`/kiểm tra phụ thuộc, rate limit API, rà soát log không chứa nội dung nhạy cảm).
4. **`W7-4`:** Chế độ demo dự phòng offline sử dụng 3 golden runs thật đã ghi (`TC01`, `TC02`, `TC10` tại `backend/tests/fixtures/golden_runs/`) để chạy demo mượt ngay cả khi tắt mạng lúc bảo vệ.
5. **`W7-5` & `W7-6`:** Đưa toàn bộ số liệu thực đo từ `evaluation/W6_EVALUATION_REPORT.md` vào báo cáo cuối / slide / video demo, gắn tag phát hành `v1.0`.
