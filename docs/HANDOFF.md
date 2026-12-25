# Project Handoff — Mowsis Deep Research Agent

> **Đọc file này trước tiên khi bắt đầu phiên làm việc mới.** Tài liệu tóm tắt ngắn gọn hiện trạng thực tế của dự án để coding agent nắm ngay vị trí hiện tại, các thành phần đã hoàn thành, cổng chất lượng hiện có và bước tiếp theo cần làm.

## 1. Hiện trạng tổng quan
- **Nhánh chính:** `main` (đồng bộ với `origin/main`, đã hoàn tất cả **`v1.0`** và đợt nâng cấp **`v1.1`**).
- **Mốc đã hoàn thành:**
  - **Bản `v1.0` (100% kỹ thuật cốt lõi):** Tuần 3 (`W3-0`..`W3-8`), Tuần 4 (`W4-1`..`W4-10`), Tuần 5 (`W5-1`..`W5-5`, `W5-7`, `W5-8`), Hardening Tuần 7, Khối 1 Đánh giá Thực nghiệm (`W6-1`, `W6-2`, `W6-4`, `W6-5`, `W6-6` — bỏ `W6-3`), và Khối 2 Đóng gói & Phát hành (`W7-1`, `W7-2`, `W7-3`, `W7-4`, `W7-6`).
  - **Bản `v1.1` (`P1` → `P5` — XONG toàn bộ):**
    - **`P1` (Docker Production):** `docker-compose.prod.yml` (**5/5 container `healthy`**), Nginx proxy + Frontend Alpine `15.3 MB`.
    - **`P2` (Chunking cấu trúc & PDF dài):** `backend/app/services/chunking.py` (lọc `References`, giữ bảng Markdown lặp header, tiền tố `[Source: Title (Year) | Section: ...]`, ưu tiên `Abstract/Results/Method/Conclusion`, `PDF_MAX_CHUNKS=12`, `extract_structural_preview <= 3000` chars) + luồng upload-first trên Web UI (`_pending` + `uploaded_file_ids`).
    - **`P3` (Input & Domain Guardrail 2 tầng + HITL 1):** `validate_research_query` (`<= 2000` ký tự, chặn spam/unsafe, sanitize delimiter), phân loại `scope_status` (`in_scope | interdisciplinary_it | out_of_domain | non_research`, cờ `STRICT_IT_DOMAIN`) + `normalized_topic`; HITL 1 hiển thị `rationale` + `domain` + `research_goal` (`overview|technical|critical`), hỗ trợ `auto_approve_plan` và 1 lượt `replan`.
    - **`P4` (HITL 3 toàn diện & Song ngữ `ENG/VIE` A+B):** `backend/app/services/report_sections.py` (Surgical Section Editing khóa mục không chọn + tái dựng Mục 5 `References` bằng Python 0 orphan citations), `draft_history` + Rollback + LCS Diff + Audit Summary Bar + Graceful Budget Fallback + chống sycophancy + Bounded Targeted Re-Search (1 mini-loop `<= 2` query / `<= 3` nguồn & doc, ngân sách `>= 20k`) + Song ngữ `output_language: auto|vi|en` + `POST /api/v1/research/{id}/translate` (cache RAM + SQLite bền vững theo `sha256(source_markdown)`, kiểm chứng song ánh `[^REF_X]`) + `fonts-dejavu-core` cho PDF tiếng Việt UTF-8 trong Docker.
    - **`P5` (Kiểm thử, Spec/OpenAPI & Phát hành `v1.1`):** đồng bộ `docs/spec/*` + `docs/openapi.json` (`1.1.0`) và kiểm chứng rebuild Docker prod.
  - **Cập nhật sau `v1.1` (đã tích hợp trên `main`):**
    - **UI Redesign Light Academic (4 phase):** Single Light theme (`#FAFAF9`, `#FFFFFF`, accent teal `#0F766E`), font bundle cục bộ (`Inter`, `Source Serif 4`, `JetBrains Mono` subset `latin` + `vietnamese`), icon `lucide-react` (không emoji/gradient/glow), tách 3 HITL sheets trong `frontend/src/components/hitl/`.
    - **OpenAI provider thứ 3 & Runtime Hardening:** Hỗ trợ `LLM_PROVIDER=gemini|claude|openai` và `EMBEDDING_PROVIDER=gemini|openai` (768d); `research_sessions.active_seconds` chỉ đếm thời gian agent chạy (tạm dừng khi chờ HITL); rate limiter chỉ tin `X-Forwarded-For` từ trusted proxy; `CitationGuard` chịu bot-gate (`401/403/406/429/503`) và giữ dấu thập phân/từ viết tắt; **PDF Guardrail (`89f485d`)** chặn PDF scan/rỗng (`$0` LLM) và PDF ngoài chủ đề/CNTT ngay tại `planner_node` kèm nút khôi phục nhanh trên UI.
    - **Sửa lỗi kỹ thuật (audit sau rà soát):** sửa kwargs `SessionBudget` và `_resolve_agent_model()` cho `openai` trong `evaluation/runner.py`; thêm `estimate_llm_cost_usd` (không áp giá Gemini cho `claude`/model lạ); cache SQLite bền vững cho `/translate`; cache LRU+TTL giới hạn `1024`/`3600s` cho `citation_guard`; cho phép inject `llm=` trong `extract_key_findings`; từ chối WebSocket mã `4404` khi phiên không tồn tại (và dừng auto-reconnect ở frontend); gỡ 6 package npm không dùng.
- **Lưu ý Rule 8:** Số liệu benchmark 30 runs (`evaluation/W6_EVALUATION_REPORT.md`) là kết quả thực đo của bản `v1.0` (`v2` prompt); chưa chạy lại benchmark đầy đủ cho `v1.1`.
- **Hạng mục cuối kỳ của sinh viên (`W7-5`):** Ghép số liệu `evaluation/W6_EVALUATION_REPORT.md` + 5 biểu đồ `report/weekly/images_week8/` vào báo cáo in nộp, slide bảo vệ và quay video demo (có chế độ offline `scripts/run_demo_backend.py --mode golden`).
- **Hạng mục tạm gác có chủ đích:**
  - `W5-6` (Google OAuth2 & UC-13 Phản hồi nguồn): trong `docs/plan.md` ghi rõ *"mở rộng, làm nếu đủ thời gian"*.
  - `W6-3` (so sánh lại baseline Đồ án 2): bỏ qua theo quyết định người dùng.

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
| **PostgreSQL & Checkpointer** | `db/models.py`, `db/enums.py`, `db/session.py`, `db/repository.py`, `alembic/` | 6 bảng ORM chuẩn Spec 02 + `SessionStatus` 13 trạng thái; Alembic head `b7c1d2e3f4a5` (`active_seconds`); `AsyncPostgresSaver` nối trong `main.py` lifespan + `ResearchRepository` lưu `research_sessions`/`sources`/`final_reports` & khôi phục sau restart; script `scripts/reset_db.py`. |
| **LLM & Embedding** | `services/llm_service.py`, `services/embedding_service.py` | Hỗ trợ 3 provider `gemini | claude | openai` qua `LLM_PROVIDER` (`estimate_llm_cost_usd` trong `models/budget.py` dùng bảng giá tài liệu hóa cho Gemini & `gpt-6-luna`, trả `None` nếu chưa có giá tham chiếu); structured JSON output, retry tenacity, đếm token; embedding `gemini-embedding-001` hoặc OpenAI `text-embedding-3-small` đều 768 chiều + SQLite SHA-256 cache. |
| **Qdrant & Neo4j** | `services/qdrant_service.py`, `services/chunking.py`, `services/neo4j_service.py` | Qdrant 768d cosine dùng `query_points`, luôn lọc `session_id`; `chunking.py` (v1.1) lọc `References`, giữ bảng lặp header, tiền tố `[Source: Title (Year) \| Section: ...]`, ưu tiên `Abstract/Results/Method/Conclusion` (`PDF_MAX_CHUNKS=12`). Neo4j pluggable qua `ENABLE_NEO4J`, hỗ trợ Aura Cloud, `MERGE` idempotent với ràng buộc kép `(session_id, ref_id)` và `author_id`. |
| **5 Tools lõi** | `tools/search_papers.py`, `search_web.py`, `cache.py`, `read_url.py`, `parse_pdf.py`, `extract_findings.py` | Semantic Scholar dùng header `x-api-key`, `aiolimiter` 1.2s (< 1 req/s theo khuyến cáo của AI2), cache SQLite 7 ngày; Tavily async; `read_url` chặn SSRF kể cả redirect (<= 5MB, 15s); `parse_pdf` (`pymupdf4llm`) giữ bảng Markdown & cảnh báo scan PDF; `extract_findings` (prompt `prompts/extract_findings_v1.py`) đối soát chuỗi `evidence` trong văn bản gốc. |
| **LangGraph 10 Nodes & Guardrails** | `graph/state.py`, `workflow.py`, `edges.py`, `graph/nodes/*`, `services/report_sections.py`, `guardrails/citation_guard.py`, `content_safety.py`, `services/audit_logger.py` | 7 node xử lý + 3 node HITL độc lập (`plan_approval`, `source_curation`, `report_review`) tuân thủ Quy tắc 2. Guardrail 2 tầng (`validate_research_query` + `scope_status` / `STRICT_IT_DOMAIN`); `plan_approval` hỗ trợ `auto_approve_plan` & 1 lượt `replan`; `synthesizer` + `report_sections.py` hỗ trợ Surgical Section Rewrite, Python References (0 orphan), `draft_history`, Graceful Budget Fallback, Bounded Targeted Re-Search (1 mini-loop) và Protected-Token Translation `VIE/ENG`. |
| **Web API, WS, Upload, Export** | `services/session_runner.py`, `api/websocket.py`, `services/upload_service.py`, `services/export_service.py`, `api/routes/{research,export,graph}.py` | Chạy LangGraph nền không chặn, `resume` idempotent (404/409/422), `POST /{id}/translate` (cache + >= 8k token); WS `v1` có bộ đệm 500 sự kiện & replay `?last_event_id=N`; upload PDF hỗ trợ upload-first (`_pending` + `uploaded_file_ids`) lẫn legacy `session_id`, kiểm tra `%PDF-`, MIME, <= 25 MB; export `.md`, `.pdf` (PyMuPDF Story + `fonts-dejavu-core` UTF-8 tiếng Việt, hỗ trợ `?lang=vi\|en`), `.bib` (`@article`/`@misc`); graph trả `{enabled:false}` khi tắt Neo4j và `503` khi lỗi. |

### Frontend (`frontend/src/`) — React 19 + Light Academic UI
- `types/research.ts`, `services/api.ts`, `hooks/useResearchWebSocket.ts` (v1 envelope, auto-reconnect + `last_event_id` replay, dừng reconnect khi nhận mã `4404`), `styles/{tokens,fonts,primitives}.css` (1 theme Light duy nhất, font cục bộ `latin` + `vietnamese`, `lucide-react`, không emoji/gradient/glow).
- 4 màn hình & 3 HITL sheets tách riêng (`components/hitl/{PlanApprovalSheet,SourceCurationSheet,ReportReviewSheet}.tsx`): `ResearchInput.tsx` (upload-first PDF <= 25 MB, segmented controls, `Tùy chọn nâng cao` đóng mặc định, draft recovery qua `utils/researchDraft.ts`), `ResearchProgress.tsx` (stepper 6 bước, thanh ngân sách token, timeline dọc 24h, khôi phục khi PDF/đề tài bị từ chối), `ReportView.tsx` (3 cột: TOC sticky, nội dung serif, rail metrics + citation inspector, dropdown `Xuất` `.md/.pdf/.bib`, `VI|EN`), `KnowledgeGraph.tsx` (4 hình dạng + màu chống mù màu, cỡ theo degree, highlight hàng xóm 1-hop, nhãn tiếng Việt + tooltip).

### Scripts tiện ích (`scripts/`)
- `scripts/check_env.py` — smoke test 8 dịch vụ (`.env`, Gemini LLM, Embedding 768d, Tavily, Semantic Scholar, Postgres, Qdrant, Neo4j).
- `scripts/run_research_cli.py` — chạy nghiên cứu tương tác qua terminal đủ 3 HITL hoặc `--no-hitl` cho benchmark tự động.
- `scripts/run_demo_backend.py` — chạy FastAPI + LangGraph bằng `FakeLLM` xác định trên cổng 8000 (không cần API key/Docker) để UAT UI hoặc chạy E2E.
- `scripts/reset_db.py` — reset bảng PostgreSQL + `alembic upgrade head` + `PostgresSaver.setup()`.

## 4. Cổng chất lượng đã xác nhận (mốc hiện hành `2026-12-25`)
- **Backend Unit Tests:** **`173 passed, 16 deselected`** (`cd backend; .\.venv\Scripts\pytest -m "not integration and not e2e"`) — chạy 100% offline, chặn socket ngoại vi và cô lập SQLite `translation_cache` trong `conftest.py`.
- **Playwright Browser E2E Tests:** **`5 passed, 184 deselected`** (`cd backend; .\.venv\Scripts\pytest -m e2e`) — chạy Chromium headless với `scripts/run_demo_backend.py` + Vite frontend (4 luồng `v1.0` + luồng `v1.1` kiểm thử Research Goal, HITL 1 rationale/replan, HITL 3 Audit Bar/Diff/Bilingual `ENG/VIE`).
- **Ruff Linter:** `0 errors` (`cd backend; .\.venv\Scripts\ruff check . ..\scripts`).
- **Mypy Type Check:** `0 errors` trên **80 tệp nguồn** (`cd backend; .\.venv\Scripts\mypy app ..\scripts`).
- **Frontend Build & Security Audit:** `tsc -b && vite build` **PASSED** (0 lỗi TypeScript), `npm run lint` 0 lỗi (1 cảnh báo có sẵn tại `useResearchWebSocket.ts:294`), `npm uninstall` đã dọn 6 package thừa (**0 vulnerabilities**).
- **Thực nghiệm Khối 1 (`W6-1`..`W6-6` — đo trên bản `v1.0`):** `evaluation/W6_EVALUATION_REPORT.md` & `evaluation/benchmark_summary.md` — 30/30 lượt benchmark chính thức (`benchmark_results.json`), 30 nhãn tay hiệu chỉnh Claude Judge (`calibration_report.json`), 15/15 lượt Ablation (`ablation_*.json`), 3 golden runs (`backend/tests/fixtures/golden_runs/`).
- **Đóng gói, Bảo mật & Demo (`W7-1`..`W7-6` + `v1.1`):** `docker-compose.prod.yml` đã build & kiểm chứng chạy thực tế 5/5 container `healthy` (kèm `fonts-dejavu-core` xuất PDF tiếng Việt UTF-8 không lỗi dấu).
- **Báo cáo tuần & ảnh minh chứng:** `report/weekly/bao_cao_tuan_3_4.md` + `report/weekly/images/`, `report/weekly/bao_cao_tuan_6.md` + `report/weekly/images_week5/` (7 ảnh), `report/weekly/bao_cao_tuan_7.md` + `report/weekly/images_week7/` (5 ảnh), và `report/weekly/bao_cao_tuan_8.md` + `report/weekly/images_week8/` (5 ảnh).

## 5. Lưu ý môi trường cục bộ (Windows / PowerShell)
- **Python venv:** `backend\.venv\Scripts\python.exe` (Python 3.11).
- **Tệp bí mật:** `backend/.env` (được `.gitignore` chặn) đã có đủ `GOOGLE_API_KEY`, `CLAUDE_API_KEY`, `TAVILY_API_KEY`, `SEMANTIC_SCHOLAR_API_KEY`, `POSTGRES_*`, và thông tin Neo4j Aura Cloud.
- **Chạy Docker Production trọn bộ (1 lệnh):**
  ```powershell
  docker compose -f docker-compose.prod.yml --env-file backend/.env up -d --build --wait
  # Mở http://localhost:3000 (Swagger: http://localhost:3000/docs)
  # Tắt stack: docker compose -f docker-compose.prod.yml --env-file backend/.env down
  ```
- **Khởi động DB dev trước khi chạy local/benchmark:**
  ```powershell
  docker compose --env-file backend/.env up -d postgres qdrant
  backend\.venv\Scripts\python scripts/check_env.py
  ```
  *(Lưu ý: gói Neo4j Aura Free có thể tự tạm dừng sau ~72h không hoạt động — cần bấm Resume trên Aura Console nếu chạy dev nối Aura; ở `docker-compose.prod.yml` mặc định nối container `neo4j` cục bộ nên không phụ thuộc Aura).*
- **Chạy chế độ demo UI không cần DB/API:**
  ```powershell
  backend\.venv\Scripts\python scripts/run_demo_backend.py --mode golden --golden-tc TC01
  # Terminal 2:
  cd frontend; npm.cmd run dev
  ```

## 6. Việc tiếp theo (sau phát hành `v1.1`)
1. **Hạng mục bảo vệ của sinh viên (`W7-5`):** Hoàn thiện báo cáo cuối kỳ, slide thuyết trình, video demo (dùng `scripts/run_demo_backend.py --mode golden` cho demo dự phòng 100% offline).
2. *(Tùy chọn theo Rule 8)*: Chạy mini-benchmark A/B trên 2–3 TC tiêu biểu (`TC01`, `TC07`, `TC09`) nếu muốn đưa số liệu thực đo mới của `v1.1` vào phụ lục báo cáo.
3. **Báo cáo tiến độ Google Docs:** Lưu ý máy Windows đang thiếu Root CA Google Trust Services `GTS Root R1/R4` trong `Cert:\LocalMachine\Root` khiến `gdocs` CLI lỗi `SEC_E_UNTRUSTED_ROOT`; chạy `certutil -generateSSTFromWU roots.sst; certutil -addstore -f root roots.sst` bằng PowerShell Admin trước khi đồng bộ lại.
