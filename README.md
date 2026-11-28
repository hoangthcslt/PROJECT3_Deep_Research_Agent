# 🔬 AI DEEP RESEARCH AGENT (MOWSIS)
### Hệ thống Hỗ trợ Khảo sát, Phân tích và Tổng hợp Tài liệu Khoa học ngành CNTT bằng AI Agent

> **Đồ án 3 (Capstone Project 3) — Đại học Bách Khoa Hà Nội (HUST)**  
> **Sinh viên thực hiện:** Nguyễn Đình Hoàng, Lục Anh Tuấn  
> **Giảng viên hướng dẫn:** TS. Nguyễn Thị Oanh  

---

## 📌 Tổng quan Đề tài

Trong nghiên cứu khoa học ngành Công nghệ Thông tin (CNTT), sinh viên và nghiên cứu viên thường mất từ **2–3 tuần** để đọc hàng chục bài báo (survey papers), bóc tách thủ công các thông tin then chốt như *bài toán, kiến trúc mô hình, tập dữ liệu (dataset), độ đo benchmark* và tổng hợp thành báo cáo tổng quan.

**MOWSIS (Deep Research Agent)** là hệ thống AI Agent tự động hóa toàn diện quy trình khảo sát tài liệu học thuật theo chu trình khép kín:
$$\text{Lập kế hoạch} \longrightarrow \text{Tìm kiếm đa nguồn} \longrightarrow \text{Đọc sâu PDF} \longrightarrow \text{Trích xuất có cấu trúc} \longrightarrow \text{Phản tư & Lặp} \longrightarrow \text{Tổng hợp báo cáo}$$

Hệ thống tuân thủ nghiêm ngặt nguyên tắc **"No Citation, No Claim"** (không trích dẫn — không khẳng định), đảm bảo mọi luận điểm đều có căn cứ học thuật rõ ràng (Title, Authors, Year, DOI/ArXiv link).

---

## 🏛️ Kiến trúc Hệ thống (System Architecture)

Hệ thống được xây dựng trên nền tảng **LangGraph State Machine** dạng chu trình lặp (Cyclic Graph) có khả năng tự đánh giá và phản tư (*Self-Reflection*):

```
Người dùng (Web UI)
       │
       ▼
[FastAPI Gateway] ── (WebSocket Stream tiến trình thời gian thực)
       │
       ▼
┌────────────────── LangGraph State Machine (7 Cognitive Nodes) ──────────────────┐
│                                                                                 │
│  [1. Planner]      : Phân tích đề tài thành 3-5 truy vấn học thuật đa chiều     │
│        │                                                                        │
│        ▼                                                                        │
│  [2. Searcher]     : Thu thập metadata (Semantic Scholar API + Tavily Search)   │
│        │                                                                        │
│        ▼                                                                        │
│  [3. Reader]       : Đọc sâu nội dung toàn văn PDF (PyMuPDF4LLM) & Web (httpx)  │
│        │                                                                        │
│        ▼                                                                        │
│  [4. Extractor]    : Bóc tách cấu trúc (Bài toán, Phương pháp, Baseline, Metric) │
│        │                                                                        │
│        ▼                                                                        │
│  [5. KG Builder]   : Trích xuất thực thể & quan hệ (Neo4j - Pluggable)          │
│        │                                                                        │
│        ▼                                                                        │
│  [6. Reflector]    : Đánh giá khoảng trống tri thức (Đủ? → 7 | Chưa? → Lặp lại 2)│
│        │             (Tối đa 3 vòng lặp nhận thức)                              │
│        ▼                                                                        │
│  [7. Synthesizer]  : Tổng hợp báo cáo Markdown học thuật kèm danh mục trích dẫn │
│                                                                                 │
└─────────────────────────────────────────────────────────────────────────────────┘
       │
       ├─► Qdrant Vector DB   : Lưu trữ Vector Embeddings tài liệu
       ├─► Neo4j Graph DB     : Đồ thị tri thức thực thể & quan hệ (Tùy chọn)
       └─► PostgreSQL         : Quản lý người dùng, phiên và lịch sử nghiên cứu
```

---

## 🚀 Tính năng Hệ thống

### 1. Tính năng Cốt lõi (MVP Features — Bắt buộc)
- **[F01] Khởi tạo & Phân tích Đề tài (Topic Deconstruction):** Phân rã từ khóa của người dùng thành các truy vấn con đa chiều (cơ sở lý thuyết, kiến trúc tiên tiến SOTA, benchmark).
- **[F02] Tìm kiếm Học thuật Đa nguồn (Multi-Source Search):** Tích hợp Semantic Scholar API (tìm bài báo có peer-reviewed) và Tavily Search (báo cáo kỹ thuật, whitepaper).
- **[F03] Đọc sâu & Bóc tách PDF (Deep Parsing):** Tải và phân tích PDF nhiều cột, trích xuất cấu trúc khoa học (Problem, Method, Dataset, Baseline, Metric).
- **[F04] Tổng hợp Báo cáo Học thuật (Academic Synthesis):** Tạo báo cáo tổng quan đa góc nhìn (Comparison table, Ưu/Nhược điểm) kèm Citation Guardrail chặt chẽ.
- **[F05] Kiểm soát Ngân sách & Thời gian (Session Budget):** Ngắt phiên tự động khi đạt ngưỡng ngân sách (Budget limit: 150.000 tokens, 3–5 phút, ~$0.02–$0.05).
- **[F06] Giám sát Thời gian thực (Real-time Progress Stream):** Truyền trạng thái từng node của Agent về giao diện thông qua kết nối WebSocket.

### 2. Tính năng Mở rộng (Extended Features — Tiềm năng)
- **[FE01] Trực quan hóa Đồ thị Tri thức (Knowledge Graph):** Trực quan hóa mạng lưới quan hệ giữa Tác giả, Bài báo, Phương pháp trên giao diện React bằng Neo4j (*Pluggable via `ENABLE_NEO4J`*).
- **[FE02] Tương tác Người dùng trong chu trình (HITL Curation):** Cho phép người dùng duyệt danh sách tài liệu hoặc gợi ý hướng nghiên cứu trước khi tổng hợp.
- **[FE03] Xuất Báo cáo Đa định dạng:** Hỗ trợ xuất file định dạng PDF chuẩn báo cáo khoa học và tệp trích dẫn `references.bib` (BibTeX).
- **[FE04] Trợ lý Cá nhân hóa theo Tài khoản:** Lưu lịch sử theo tài khoản Google, tự động học phong cách và ưu tiên tài liệu người dùng quan tâm trong các lần nghiên cứu sau.

---

## 🛠️ Công nghệ & Mô hình Sử dụng

| Thành phần | Công nghệ / Mô hình | Rationale / Lý do lựa chọn |
|:---|:---|:---|
| **Core LLM** | `Google Gemini 2.5 Flash` | Tốc độ suy luận cao, Context window 1M tokens, hỗ trợ native Structured Output, chi phí tối ưu (~$0.075/1M tokens). |
| **Embedding Model** | `Google text-embedding-005` | Mô hình nhúng văn bản chính thức hiện hành, 768 dimensions, tối ưu ngữ nghĩa học thuật. |
| **Agent Framework** | `LangGraph (Python)` | Quản lý trạng thái đồ thị có chu trình (Cyclic), hỗ trợ Breakpoint, Persistence và streaming. |
| **Academic Search** | `Semantic Scholar API` | Kho dữ liệu hơn 200M bài báo học thuật, hỗ trợ trích xuất Citation Graph và BibTeX. |
| **Web Search** | `Tavily Search API` | Công cụ tìm kiếm thiết kế riêng cho AI Agent, tự động lọc nhiễu và trích xuất nội dung bài viết. |
| **PDF Extraction** | `PyMuPDF4LLM` | Bóc tách PDF đa cột thành Markdown có cấu trúc, giữ nguyên cấu trúc bảng biểu và công thức. |
| **Vector Database** | `Qdrant` | Hiệu năng cao (viết bằng Rust), hỗ trợ lọc payload metadata bài báo tốc độ dưới 10ms. |
| **Graph Database** | `Neo4j Community 5.x` | Lưu trữ đồ thị tri thức thực thể học thuật (*Module cắm rút Pluggable*). |
| **Relational DB** | `PostgreSQL 16` | Lưu trữ cấu trúc phiên làm việc, tài khoản và log lịch sử. |
| **Backend API** | `FastAPI (Python 3.12)` | Bất đồng bộ (AsyncIO), tích hợp Swagger Docs và WebSocket endpoint. |
| **Frontend UI** | `React 18 + Vite + TypeScript` | Giao diện Dark theme hiện đại, trực quan hóa tiến trình và đồ thị tri thức. |

---

## 📊 Chỉ số Đánh giá & Mục tiêu (Evaluation Metrics)

| Chỉ số | Định nghĩa | Mục tiêu Đề tài |
|:---|:---|:---:|
| **Source Retrieval Rate (SRR)** | Tỷ lệ bài báo thu thập đúng chủ đề CNTT được truy vấn | **$\ge 85\%$** |
| **Faithfulness Score** | Tỷ lệ luận điểm trong báo cáo có bằng chứng trích dẫn xác thực | **$\ge 90\%$** |
| **Academic Nuance Level (ANL)** | Độ chuẩn xác về cấu trúc thông tin (bài toán, dataset, baseline, metric) | **$\ge 4.0 / 5.0$** |
| **Thời gian thực thi / phiên** | Tổng thời gian hoàn thành 1 phiên nghiên cứu tự động | **$3 - 5\text{ phút}$** |
| **Chi phí / phiên (Cost)** | Chi phí API trung bình cho 1 lượt khảo sát toàn diện | **$\$0.02 - \$0.05$** |

---

## ⚡ Hướng dẫn Khởi chạy (Quick Start)

### 1. Khởi động Hạ tầng Database (Docker)
Yêu cầu: Máy tính đã cài đặt và bật **Docker Desktop**.
```bash
docker compose up -d
```
*Lệnh này sẽ khởi chạy 3 container: PostgreSQL (cổng 5432), Qdrant (cổng 6333), Neo4j (cổng 7474 & 7687).*

---

### 2. Cấu hình và Khởi động Backend (FastAPI)

1. Di chuyển vào thư mục backend:
   ```bash
   cd backend
   ```
2. Khởi tạo file biến môi trường:
   ```bash
   cp .env.example .env
   # Mở file .env và điền các khóa API: GOOGLE_API_KEY, TAVILY_API_KEY
   ```
3. Kích hoạt môi trường ảo Python:
   - **Trên Windows (PowerShell):**
     ```powershell
     .\venv\Scripts\Activate.ps1
     ```
   - **Trên Linux / macOS:**
     ```bash
     source venv/bin/activate
     ```
4. Cài đặt các thư viện (nếu chưa cài):
   ```bash
   pip install -r requirements.txt
   ```
5. Chạy Backend Server:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
   *Backend Swagger UI sẵn sàng tại: `http://localhost:8000/docs`*

---

### 3. Khởi động Frontend (React + Vite)

1. Mở cửa sổ Terminal mới và di chuyển vào thư mục frontend:
   ```bash
   cd frontend
   ```
2. Cài đặt packages và chạy dev server:
   ```bash
   npm install
   npm run dev
   ```
   *Truy cập giao diện nghiên cứu tại: `http://localhost:5173`*

---

## 📁 Cấu trúc Thư mục Dự án

```
Deep Research Agent/
├── docs/                         # Hồ sơ thiết kế, SRS, SAD & biên bản
│   ├── PROJECT_DETAILED_REPORT.md# Báo cáo phân tích thiết kế chi tiết
│   ├── BAO_CAO_TIEN_DO.md        # Báo cáo tiến độ hàng tuần
│   ├── IMPLEMENTATION_PLAN.md    # Kế hoạch chi tiết theo tuần
│   └── brainstorm/               # 7 tài liệu thiết kế nghiệp vụ chi tiết
├── backend/
│   ├── app/
│   │   ├── main.py               # Điểm khởi chạy FastAPI & CORS
│   │   ├── config.py             # Quản lý cấu hình & biến môi trường
│   │   ├── models/               # Pydantic schemas (State, Research, Report)
│   │   ├── graph/                # LangGraph State Machine
│   │   │   ├── state.py          # Định nghĩa ResearchState
│   │   │   ├── workflow.py       # Khởi tạo đồ thị chu trình
│   │   │   ├── edges.py          # Điều kiện định tuyến phản tư
│   │   │   └── nodes/            # 7 node nhận thức của Agent
│   │   ├── tools/                # 5 công cụ thu thập & xử lý tài liệu
│   │   ├── services/             # Qdrant, Neo4j, Gemini Embedding
│   │   ├── guardrails/           # Citation Guardrail & Budget Watcher
│   │   └── api/                  # REST Endpoints & WebSocket Handler
│   ├── requirements.txt          # Danh sách thư viện Python
│   └── .env.example              # Mẫu khai báo biến môi trường
├── frontend/
│   ├── src/
│   │   ├── pages/                # 4 màn hình: Input, Progress, Report, KG
│   │   ├── hooks/                # Custom hooks (WebSocket streaming)
│   │   ├── services/             # API Axios client
│   │   ├── types/                # TypeScript interface contracts
│   │   ├── App.css               # Hệ thống giao diện Dark Glassmorphism
│   │   └── main.tsx              # Điểm khởi chạy React SPA
│   ├── package.json
│   └── vite.config.ts
├── docker-compose.yml            # Hạ tầng PostgreSQL, Qdrant, Neo4j
└── README.md                     # Tài liệu hướng dẫn dự án
```

---

## 📜 Bản quyền & Giấy phép
Dự án được thực hiện phục vụ mục đích nghiên cứu và học tập trong khuôn khổ **Đồ án 3 (Capstone Project) — Đại học Bách Khoa Hà Nội**. Nghiêm cấm mọi hành vi sao chép thương mại.
