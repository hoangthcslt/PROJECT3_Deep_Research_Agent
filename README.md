# 🔬 MOWSIS — AI Deep Research Agent (`v1.1`)

### Hệ thống Hỗ trợ Khảo sát, Phân tích và Tổng hợp Tài liệu Khoa học ngành CNTT bằng AI Agent

> **Đồ án 3 (Capstone Project 3) — Đại học Bách Khoa Hà Nội (HUST)**  
> **Sinh viên thực hiện:** Nguyễn Đình Hoàng (20235086), Lục Anh Tuấn (20235237)  
> **Giảng viên hướng dẫn:** TS. Nguyễn Thị Oanh

---

## 📌 Tổng quan Hệ thống

**MOWSIS (Deep Research Agent)** là hệ thống AI Agent tự chủ khảo sát tài liệu khoa học ngành CNTT theo chu trình có kiểm soát của con người (**Human-in-the-Loop — HITL**) tại **3 chốt duyệt độc lập** (Kế hoạch, Nguồn, Báo cáo).

Hệ thống tuân thủ tuyệt đối nguyên tắc **"No Citation, No Claim"**: mọi luận điểm thực nghiệm trong báo cáo Markdown 5 phần đều gắn thẻ trích dẫn `[^REF_X]` đối soát trực tiếp với nguồn đã đọc (Semantic Scholar, Tavily Web, PDF người dùng tải lên) và đi qua bộ kiểm định **Citation Guardrail**.

---

## 🏛️ Kiến trúc LangGraph (10 Nodes: 7 Xử lý + 3 HITL Độc lập)

```text
Người dùng (React 19 + Vite UI / CLI)
       │  REST (/api/v1/*) + WebSocket v1 (/ws/{session_id}, replay ?last_event_id=N)
       ▼
[FastAPI Gateway + RateLimit/Security Middleware + AsyncPostgresSaver]
       │
       ▼
START ──► [1. Planner (v2)] ──► [HITL 1: plan_approval (interrupt)]
                                        │ (approve)
                                        ▼
         ┌──[coverage < 0.75 & loop < max_loops]────────────────────────────┐
         ▼                                                                  │
  [2. Searcher (Scholar + Tavily + 429 fallback)] ──► [HITL 2: source_curation]
         │                                                                  │
         ▼                                                                  │
  [3. Reader (read_url SSRF-safe + parse_pdf + abstract fallback)]          │
         │                                                                  │
         ▼                                                                  │
  [4. Extractor (chunk-grounded source_id)] ──► [5. KG Builder (Neo4j, pluggable)]
         │                                                                  │
         ▼                                                                  │
  [6. Reflector (v2, per-sub-question coverage)] ───────────────────────────┘
         │ (coverage >= 0.75 hoặc loop == max_loops)
         ▼
  [7. Synthesizer (v2) + Full Citation Guard] ──► [HITL 3: report_review (max 2 rewrites)]
                                                        │ (approve)
                                                        ▼
                                                      END (COMPLETED)
```

**Lưu trữ đa mô hình:**
- **PostgreSQL 15:** Quản lý 6 bảng chuẩn Spec 02 (`users`, `user_preferences`, `research_sessions`, `sources`, `source_feedback`, `final_reports` qua Alembic) + LangGraph `AsyncPostgresSaver` checkpointing (tự khôi phục phiên sau khi khởi động lại server).
- **Qdrant (768d Cosine):** Lưu trữ vector nhúng chunk tài liệu, luôn cô lập cứng theo `session_id`.
- **Neo4j 5.x (Pluggable qua `ENABLE_NEO4J`):** Lưu đồ thị tri thức (`Source`, `Author`, `Concept`, `Finding`) bằng `MERGE` idempotent gắn `(session_id, ref_id)`, hỗ trợ cả Docker cục bộ và Neo4j Aura Cloud.

---

## 🛠️ Công nghệ & Mô hình Thực tế

| Thành phần | Công nghệ / Phiên bản thực tế | Ghi chú kỹ thuật |
| :--- | :--- | :--- |
| **Core Agent LLM** | `Google Gemini 2.5 Flash` *(hoặc `Claude Haiku`, hoặc OpenAI `OPENAI_MODEL`)* | Cấu hình qua `LLM_PROVIDER=gemini\|claude\|openai` trong `.env` (embedding có thể chuyển sang OpenAI qua `EMBEDDING_PROVIDER=openai`, vẫn 768 chiều); gọi thống nhất qua `llm_service` (retry tenacity, đếm token, `SessionBudget` cứng). |
| **Judge độc lập (W6-2)** | `Anthropic Claude Sonnet` (`CLAUDE_JUDGE_MODEL`) | Họ mô hình độc lập với Gemini, chống *self-preference bias*. |
| **Embedding Model** | `gemini-embedding-001` (`768 dims`) | Dùng SDK `google-genai` v1beta + **SQLite SHA-256 Embedding Cache**. |
| **Agent Framework** | `LangGraph` + `AsyncPostgresSaver` | 10 node (3 HITL tách node riêng, không gọi lại LLM khi resume). |
| **Search & Parsing** | `Semantic Scholar API` (`aiolimiter` 1 req/s), `Tavily Search`, `PyMuPDF4LLM`, `httpx` | SQLite cache cho Search & `read_url`; bảo vệ SSRF (cả redirect); giữ bảng Markdown từ PDF; fallback abstract khi gặp paywall/403. |
| **Backend & API** | `FastAPI` (Python 3.11) + `Alembic` | OpenAPI 3.1 (`v1.1.0`, `docs/openapi.json`), WebSocket v1, Rate Limiting (`60 req/min/IP`), Guardrail 2 tầng, Chunking cấu trúc giữ bảng, Surgical Section Edit + Bounded Re-Search, dịch song ngữ `/translate` (có cache), xuất `.md` / `.pdf` (UTF-8 tiếng Việt `fonts-dejavu-core`) / `.bib`. |
| **Frontend UI** | `React 19` + `TypeScript` + `Vite` + `Nginx` | 4 màn hình: Input (upload-first PDF, mục tiêu khảo sát, ngôn ngữ báo cáo), Live Progress + 3 HITL Modals (rationale + 1-shot replan, Audit Bar + Rollback + Diff + ENG/VIE), Report Viewer + Citation Popover + chuyển đổi song ngữ, Knowledge Graph (`react-force-graph-2d`). |
| **Testing & CI** | `pytest` (144 offline unit tests), `Playwright` (5 E2E Chromium), `ruff`, `mypy` | GitHub Actions chạy tự động cả `backend-unit` và `e2e-playwright`. |

---

## 📊 Kết quả Đánh giá Thực nghiệm (`W6-1` → `W6-6` — đo trên bản `v1.0` / prompt `v2`)

Chạy thực nghiệm thật trên **10 Test Cases (`TC01`–`TC10`) × 3 lượt = 30 runs (`0` lỗi fail)** với phiên bản prompt `v2` đóng băng (`gemini-2.5-flash`), chấm chéo bởi **Claude Sonnet Judge v2** (đã hiệu chỉnh trên **30 luận điểm gán nhãn tay mù**: Raw Agreement `73.33%`, Cohen's κ = `0.4872`, Recall `91.67%`). Chi tiết đầy đủ tại [`evaluation/W6_EVALUATION_REPORT.md`](evaluation/W6_EVALUATION_REPORT.md).

| Chỉ số | Mục tiêu (Spec 00) | Thực đo `v2` (Mean ± Std, `n=30`) | p50 / p95 | Trạng thái |
| :--- | :---: | :---: | :---: | :---: |
| **Citation Validity (hậu Guardrail)** | `100.0%` | **100.00% ± 0.00%** *(tiền Guard: 83.34%)* | `100.0% / 100.0%` | **ĐẠT (30/30)** |
| **TC10 Zero-Data Refusal Accuracy** | `100.0%` | **100.00% ± 0.00%** (`3/3`) | — | **ĐẠT (3/3)** |
| **ANL (Average Number of Loops)** | `1.8 – 2.5` | **2.10 ± 0.55** | `2.0 / 3.0` | **ĐẠT** |
| **Độ trễ / phiên** | `180 – 300 s` | **138.7 ± 31.1 s** | `137.8s / 190.9s` | **VƯỢT MỤC TIÊU** |
| **Token / phiên** | `<= 150,000` | **41,562 ± 6,839** | `42,175 / 52,384` | **VƯỢT MỤC TIÊU** |
| **Chi phí ước tính / phiên (USD)** | `<= $0.10` | **$0.0359 ± $0.0064** | `$0.0366 / $0.0465` | **VƯỢT MỤC TIÊU** |
| **Faithfulness (Claude Judge v2)** | `>= 95.0%` | **78.91% ± 11.87%** | `79.5% / 94.6%` | Ghi nhận giới hạn |
| **SRR tự động (ngoài TC10)** | `>= 85.0%` | **60.85% ± 20.21%** *(tổng 10 TC: 55.79%)* | `63.3% / 84.1%` | Không lọc HITL 2 |
| **Coherence (thang 1–5)** | `>= 4.0` | **3.84 ± 0.37** | `3.90 / 4.41` | Sát mục tiêu |

- **Ablation (`W6-4`, 5 TC phân tầng):** Tắt Reflector làm giảm `Coverage` `-35.5%` và `Faithfulness` `-8.53 pp`; tắt Citation Guard làm giảm `Citation Validity` xuống `93.33%` (trên 30 runs `full`, Guard chặn **37 link chết**, **4 thẻ ảo** và **17 câu thiếu nguồn**); 3 chốt HITL chỉ thêm `+3.4s` / `+$0.0012` chi phí kiến trúc.
- **Vòng xoắn ốc `W6-5` (`v1 → v2`):** `TC07` (PDF) tăng SRR **`36.4% → 73.9%` (+37.5 pp)**, `Completeness` **`+0.49`**, `Coherence` **`+0.19`**, `Faithfulness` **`+1.48 pp`**.

---

## ⚡ Hướng dẫn Khởi chạy

### Cách 1: Đóng gói Production 1 lệnh bằng Docker (`W7-1` — Khuyên dùng trên máy sạch)
Yêu cầu: đã cài **Docker Desktop**.
```bash
# 1. Tạo tệp cấu hình bí mật từ mẫu (điền API keys & POSTGRES_PASSWORD, NEO4J_PASSWORD)
cp backend/.env.example backend/.env

# 2. Build và khởi chạy trọn bộ 5 container (Postgres, Qdrant, Neo4j, Backend auto-migration, Frontend Nginx)
docker compose -f docker-compose.prod.yml --env-file backend/.env up -d --build
```
- **Giao diện Web:** `http://localhost:3000`
- **API Swagger / OpenAPI:** `http://localhost:3000/docs` (hoặc `http://localhost:8000/docs`)
- **Healthcheck:** `http://localhost:3000/health`
- *(Lưu ý Neo4j trong Docker Prod)*: Mặc định `backend` kết nối thẳng tới container `neo4j` cục bộ (`bolt://neo4j:7687`, user/db `neo4j`) ngay cả khi `backend/.env` đang chứa thông tin Neo4j Aura cho môi trường dev. Nếu muốn bản prod nối sang Aura, khai báo thêm `PROD_NEO4J_URI`, `PROD_NEO4J_USER`, `PROD_NEO4J_DATABASE` trong `backend/.env`.

---

### Cách 2: Chế độ Demo Dự phòng 100% Offline cho Bảo vệ (`W7-4` — Không cần mạng, không cần Docker/API key)
Phát lại trực tiếp **3 lượt thực nghiệm thật đã ghi (`TC01`, `TC02`, `TC10`)** kèm đầy đủ 3 chốt HITL (có viết lại HITL 3), WebSocket streaming, xuất `.md`/`.pdf`/`.bib` và Đồ thị tri thức:
```powershell
# Terminal 1 — Khởi chạy Offline Golden-Run Demo Backend
backend\.venv\Scripts\python.exe scripts\run_demo_backend.py --mode golden

# Terminal 2 — Khởi chạy Frontend
cd frontend
npm run dev
```
Truy cập `http://localhost:5173` và nhập đề tài tương ứng `TC01` (LangGraph/CrewAI/AutoGen), `TC02` (Attention/Transformer), hoặc `TC10` (Mamba + Quantum Gravity). Kiểm tra danh sách kịch bản offline tại `GET http://127.0.0.1:8000/api/v1/demo/golden-cases`.

---

### Cách 3: Chạy phát triển cục bộ (Local Development trên Windows PowerShell / Linux)
```powershell
# 1. Khởi chạy 3 Database cục bộ
docker compose --env-file backend/.env up -d

# 2. Kiểm tra môi trường & API keys (khuyến nghị chạy trước tiên)
backend\.venv\Scripts\python.exe scripts\check_env.py

# 3. Chạy Alembic migration & khởi động Backend (Windows tự đặt WindowsSelectorEventLoopPolicy)
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
# Chạy KHÔNG có --reload trên Windows: phải thêm --loop asyncio:SelectorEventLoop
# (uvicorn >= 0.36 tạo ProactorEventLoop trước khi app.main kịp đặt policy -> psycopg async lỗi khi khởi động)
# .\.venv\Scripts\uvicorn.exe app.main:app --port 8000 --loop asyncio:SelectorEventLoop

# 4. Terminal 2: Khởi động Frontend
cd frontend
npm install
npm run dev
```

### Chạy CLI, Kiểm thử & Benchmark
```powershell
# Chạy nghiên cứu tương tác trên terminal (đủ 3 chốt HITL)
backend\.venv\Scripts\python.exe scripts\run_research_cli.py -t "Compare LangGraph, CrewAI, and AutoGen"

# Chạy toàn bộ kiểm thử chất lượng Backend (offline, không mạng)
cd backend
.\.venv\Scripts\ruff.exe check . ..\scripts
.\.venv\Scripts\mypy.exe app ..\scripts
.\.venv\Scripts\pytest.exe -m "not integration and not e2e"

# Chạy bộ kiểm thử trình duyệt Playwright E2E
.\.venv\Scripts\pytest.exe -m e2e -v

# Chạy benchmark W6-1 + Claude Judge W6-2 (resumable)
.\.venv\Scripts\python.exe ..\scripts\run_benchmark.py --runs 3 --output ..\evaluation\benchmark_results.json
```

---

## 📁 Cấu trúc Dự án

```text
Deep Research Agent/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entrypoint, AsyncPostgresSaver lifespan, OpenAPI 1.1.0
│   │   ├── config.py                # Pydantic-settings đọc từ .env (không hardcode bí mật)
│   │   ├── api/                     # REST routes (research, translate, export, graph), WebSocket v1, middleware
│   │   ├── db/                      # SQLAlchemy ORM 6 bảng, enums, ResearchRepository
│   │   ├── evaluation/              # Bộ benchmark 10 TC, Claude Judge v2, metrics, resumable runner
│   │   ├── graph/                   # DeepResearchState, workflow 10 node, conditional edges, nodes/
│   │   ├── guardrails/              # Citation Guardrail & Content Safety / Input Guardrail
│   │   ├── models/                  # Pydantic contracts & SessionBudget cứng
│   │   ├── prompts/                 # Prompt có phiên bản (v1 & v2 đóng băng)
│   │   ├── services/                # llm_service, embedding+cache, chunking, report_sections, qdrant, neo4j, export, golden_replay
│   │   └── tools/                   # search_papers, search_web, read_url (SSRF+cache), parse_pdf, extract_findings
│   ├── alembic/                     # Migration PostgreSQL
│   ├── tests/                       # unit/ (offline), integration/ (chạy tay), e2e/ (Playwright), fixtures/ (PDF + golden_runs)
│   ├── Dockerfile & entrypoint.sh   # Image Python 3.11 non-root tự chạy Alembic migration
│   └── .env.example                 # Mẫu cấu hình đầy đủ
├── frontend/
│   ├── src/                         # React 19 + TS: 4 màn hình, useResearchWebSocket, api.ts
│   ├── Dockerfile & nginx.conf      # Multi-stage Vite -> Nginx reverse proxy (/api, /ws, security headers)
│   └── package.json
├── scripts/                         # check_env, reset_db, run_research_cli, run_demo_backend, run_benchmark, calibrate_judge, analyze_benchmark
├── evaluation/                      # Kết quả thực nghiệm JSON, calibration 30 nhãn, W6_EVALUATION_REPORT.md
├── docs/                            # spec/*, plan.md, HANDOFF.md, openapi.json, security_audit.md, uat_checklist.md
├── uml/                             # Sơ đồ PlantUML (Use Case, Activity, Sequence, Component, ERD)
├── report/weekly/                   # Báo cáo tiến độ hàng tuần kèm ảnh/biểu đồ minh chứng
├── docker-compose.yml               # Hạ tầng 3 DB cho phát triển cục bộ
└── docker-compose.prod.yml          # Đóng gói Production đầy đủ 5 dịch vụ (W7-1)
```

---

## 📚 Tài liệu Tham khảo & Đặc tả trong Kho
- **Kiến trúc & Đặc tả chuẩn:** [`docs/spec/00_overview.md`](docs/spec/00_overview.md), [`01_use_cases.md`](docs/spec/01_use_cases.md), [`02_data_and_api.md`](docs/spec/02_data_and_api.md), [`03_changes_from_old_report.md`](docs/spec/03_changes_from_old_report.md)
- **OpenAPI Schema đồng bộ:** [`docs/openapi.json`](docs/openapi.json)
- **Báo cáo Rà soát Bảo mật (`W7-3`):** [`docs/security_audit.md`](docs/security_audit.md)
- **Báo cáo Đánh giá Thực nghiệm (`W6-1`..`W6-6`):** [`evaluation/W6_EVALUATION_REPORT.md`](evaluation/W6_EVALUATION_REPORT.md)
- **Kịch bản UAT thủ công (`W5-8`):** [`docs/uat_checklist.md`](docs/uat_checklist.md)
- **Phạm vi mở rộng (Future Work):** `W5-6` (Google OAuth2 & UC-13 Phản hồi nguồn cá nhân hóa) được giữ ở nhóm tính năng mở rộng theo [`docs/plan.md`](docs/plan.md).

---

## 📜 Bản quyền
Dự án phục vụ nghiên cứu và học tập trong khuôn khổ **Đồ án 3 — Đại học Bách Khoa Hà Nội (HUST)**.
