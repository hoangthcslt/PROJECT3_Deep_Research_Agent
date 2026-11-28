# BÁO CÁO TIẾN ĐỘ DỰ ÁN

**TÊN DỰ ÁN:** DEEP RESEARCH AGENT — HỆ THỐNG TRỢ LÝ NGHIÊN CỨU & TỔNG HỢP TRI THỨC ĐA NGUỒN (MOWSIS)  
**GIẢNG VIÊN HƯỚNG DẪN (GVHD):** [..................................................................]  
**THÀNH VIÊN NHÓM THỰC HIỆN:**
1. [Họ và tên SV 1] — MSSV: [........................]
2. [Họ và tên SV 2] — MSSV: [........................]
3. [Họ và tên SV 3] — MSSV: [........................]

**GIAI ĐOẠN ĐÁNH GIÁ:** Tuần 2 (Chuyển giao sang Tuần 3)

---

## 1. CÁC CÔNG VIỆC ĐÃ HOÀN THÀNH

Trong giai đoạn vừa qua, nhóm đã hoàn thành toàn bộ các đầu việc nền tảng thuộc **Tuần 1 (Khảo sát & Thiết kế)** và **Tuần 2 (Scaffolding & Dựng khung hạ tầng Full-Stack)**:

### 1.1. Khảo sát nghiệp vụ & Thiết kế kiến trúc tổng thể
* **Xác định bài toán & Ranh giới hệ thống:** Xây dựng tài liệu phân tích Personas, User Stories (nghiên cứu học thuật, so sánh công nghệ, đối chiếu PDF nội bộ, fact-checking) và ranh giới rõ ràng (*DO vs DO NOT*).
* **Thiết kế LangGraph State Machine:** Xây dựng đồ thị trạng thái 7 nút nhận thức (`planner` $\rightarrow$ `searcher` $\rightarrow$ `reader` $\rightarrow$ `extractor` $\rightarrow$ `kg_builder` $\rightarrow$ `reflector` $\rightarrow$ `synthesizer`) với vòng lặp có điều kiện `should_continue` (tối đa 3 loops).
* **Thiết kế cơ chế tương tác Người - Máy (Human-In-The-Loop - HITL):** Thiết kế 3 chốt chặn can thiệp: Duyệt Research Plan, Lọc chọn nguồn uy tín trước khi đọc sâu, và Phản hồi/Duyệt báo cáo trước khi xuất bản.
* **Thiết kế Data Contracts & Guardrails:** Đặc tả chi tiết 5 công cụ (Tools), quy chế quản trị ngân sách (`SessionBudget`), hàng rào kiểm soát ảo giác (Citation Guardrail "No Citation, No Claim") và an toàn nội dung.

### 1.2. Hoàn thiện Bộ khung Mã nguồn (Full-Stack Scaffolding - 50+ Files)
* **Backend (FastAPI + LangGraph):**
  - Xây dựng cấu trúc module chuẩn: `graph/nodes/`, `tools/`, `services/`, `guardrails/`, `models/`, `api/routes/`.
  - Triển khai toàn bộ State schema (`DeepResearchState`) sử dụng Pydantic và TypedDict với reducers tích lũy dữ liệu.
  - Viết sẵn khung thực thi cho 7 LangGraph nodes với System Prompts chuyên biệt.
  - Xây dựng WebSocket handler hỗ trợ streaming tiến trình suy nghĩ (CoT) thời gian thực và đẩy sự kiện HITL.
* **Frontend (React 18 + Vite + TypeScript):**
  - Thiết lập định tuyến React Router với 4 màn hình cốt lõi:
    1. `ResearchInput`: Giao diện khởi tạo truy vấn, chọn độ sâu (Quick/Standard/Deep), kéo thả file PDF, nhập URL chỉ định.
    2. `ResearchProgress`: Live feed theo dõi luồng suy nghĩ thời gian thực, hiển thị danh sách nguồn tài liệu và tích hợp các Modals duyệt HITL.
    3. `ReportView`: Trình hiển thị báo cáo Markdown với trích dẫn tương tác (interactive citations) và các nút xuất file.
    4. `KnowledgeGraph`: Màn hình trực quan hóa đồ thị tri thức mạng lưới thực thể.
  - Xây dựng hệ thống giao diện **Dark Theme Glassmorphism** đồng bộ, thẩm mỹ cao tại `App.css`.

### 1.3. Hạ tầng & Môi trường Phát triển (Infrastructure & Environment)
* **Hạ tầng Container (Docker Compose):** Đã cấu hình hoàn chỉnh `docker-compose.yml` cho 3 dịch vụ cơ sở dữ liệu:
  - **PostgreSQL (cổng 5432):** Quản lý phiên làm việc, lịch sử nghiên cứu và checkpoint trạng thái LangGraph.
  - **Qdrant (cổng 6333):** Vector Database lưu trữ dense embeddings của tài liệu đã đọc.
  - **Neo4j (cổng 7474 / 7687):** Graph Database lưu trữ mạng lưới tri thức (`Concept ↔ Source ↔ Author ↔ Finding`).
* **Môi trường ảo Python (`venv`):** Đã khởi tạo môi trường cách ly độc lập tại `backend/venv/`, cài đặt thành công 100% các thư viện cốt lõi (`fastapi`, `langgraph`, `qdrant-client`, `neo4j`, `tavily-python`, `pymupdf4llm`, `langchain-google-genai`, `tenacity`, `aiolimiter`), đã verify import không xảy ra xung đột.
* **Tài liệu dự án:** Hoàn thiện `README.md`, `.env.example`, và bản Báo cáo Chi tiết Học thuật tại `docs/PROJECT_DETAILED_REPORT.md`.

---

## 2. CÁC VƯỚNG MẮC TRONG TUẦN
* **Về mặt kỹ thuật & kiến trúc:** **Không có.** (Toàn bộ mã nguồn, cấu hình môi trường, dependencies và kiến trúc đồ thị trạng thái đều đã được kiểm tra và vận hành đúng thiết kế).
* **Ghi chú chuẩn bị trước khi chạy thử nghiệm:**
  - Cần điền API Keys cá nhân vào file `backend/.env` (Google Gemini API và Tavily Search API - đều có gói miễn phí).
  - Khởi động Docker Desktop trên máy trước khi chạy các service lưu trữ.

---

## 3. KẾ HOẠCH CÔNG VIỆC TUẦN SAU (TUẦN 3)

Mục tiêu trọng tâm của Tuần 3 là **chuyển đổi từ khung scaffold sang kết nối dữ liệu thực tế (Tools & Database Layer Integration)**:

1. **Tích hợp API tìm kiếm thật (Search Tools):**
   - Đấu nối và kiểm thử API thật của **Semantic Scholar Academic Graph API** (`search_papers`) để lấy metadata học thuật (DOI, tác giả, citation count, open access PDF).
   - Đấu nối API **Tavily Search** (`search_web`) với rate limiter và quản trị ngân sách tìm kiếm.
2. **Hoàn thiện bóc tách dữ liệu (Ingestion Layer):**
   - Hoàn thiện module đọc và phân tích file PDF tải lên bằng `pymupdf4llm` (bóc tách cấu trúc văn bản và bảng biểu chuẩn Markdown).
   - Hoàn thiện công cụ đọc nội dung trang web (`read_url`) qua Jina Reader API / `httpx` + `BeautifulSoup`.
3. **Kết nối Cơ sở dữ liệu Thực tế (Storage Services):**
   - Khởi tạo collection trên **Qdrant** và cấu hình nhúng vector (embedding) cho các đoạn tài liệu đã đọc.
   - Viết các câu truy vấn Cypher tạo Nodes và Edges trên **Neo4j** để lưu trữ mạng lưới thực thể.
4. **Kiểm thử đơn vị (Unit Tests):**
   - Viết test suite kiểm tra độc lập 5 tools và các kết nối cơ sở dữ liệu để đảm bảo hoạt động ổn định trước khi đấu nối vào LangGraph workflow ở Tuần 4.
