# Báo cáo Rà soát Bảo mật Cuối kỳ (`W7-3`)

> **Hệ thống:** Mowsis Deep Research Agent (v1.0)  
> **Ngày rà soát:** `2026-12-07` | **Phạm vi:** Backend FastAPI + LangGraph, Frontend React/Vite, Docker Production Packaging, Git Repository.

## 1. Bảng Kiểm tra Bảo mật (Security Checklist)

| # | Hạng mục kiểm tra | Cơ chế bảo vệ hiện hành | Trạng thái |
| :---: | :--- | :--- | :---: |
| 1 | **Quét bí mật toàn kho Git** | Chạy regex quét toàn bộ tệp tracked (`AIzaSy`, `AQ.Ab8RN`, `sk-ant-`, `tvly-`, `PRIVATE KEY`): **0 phát hiện**. `.gitignore` và `.pre-commit-config.yaml` chặn `.env`, private key; `backend/.dockerignore` và `frontend/.dockerignore` chặn `.env` lọt vào image Docker. | **PASS** |
| 2 | **Không mật khẩu / khóa mặc định** | `backend/app/config.py` đặt mặc định rỗng (`""`) cho `google_api_key`, `claude_api_key`, `tavily_api_key`, `postgres_password`, `neo4j_password`. `docker-compose.yml` và `docker-compose.prod.yml` bắt buộc biến qua `${POSTGRES_PASSWORD:?...}` và `${NEO4J_PASSWORD:?...}`. | **PASS** |
| 3 | **Giới hạn tốc độ API (Rate Limiting)** | `backend/app/api/middleware.py` (`RateLimitAndSecurityMiddleware`) áp dụng cửa sổ trượt theo IP (`API_RATE_LIMIT_PER_MINUTE=60` mặc định, trả `429 Too Many Requests` kèm `Retry-After`) cho toàn bộ `/api/v1/*`, miễn trừ `/health` để Docker healthcheck không bị chặn. | **PASS** |
| 4 | **Header bảo mật HTTP** | Cả FastAPI middleware và Nginx production (`frontend/nginx.conf`) đều gắn `X-Content-Type-Options: nosniff`, `X-Frame-Options`, `Referrer-Policy: strict-origin-when-cross-origin`. | **PASS** |
| 5 | **Chống SSRF khi đọc URL (`read_url`)** | `backend/app/tools/read_url.py` (`validate_url_safety`) chặn scheme ngoài `http/https`, chặn `localhost`/`127.0.0.1`/`::1`/`metadata.google.internal` và toàn bộ dải IP private/loopback/link-local/reserved/multicast; **kiểm tra lại trên từng bước redirect** (tối đa 5 hop), giới hạn kích thước 5 MB, timeout 15s, luôn chạy *trước* bước tra cứu cache. | **PASS** |
| 6 | **Upload PDF an toàn (`W5-7`)** | `backend/app/services/upload_service.py` kiểm tra chữ ký nhị phân thật (`%PDF-`), MIME hợp lệ, kích thước tối đa 25 MB (khớp `client_max_body_size 26m` trên Nginx), làm sạch tên tệp chống path traversal (`../`) và lưu ngoài thư mục phục vụ web tĩnh (`backend/.data/uploads/{session_id}/`). | **PASS** |
| 7 | **Chống Prompt Injection & Content Safety** | `backend/app/guardrails/content_safety.py` kiểm tra đề tài độc hại ở Planner (`check_content_safety`), vô hiệu hóa chỉ thị ẩn từ trang web/PDF (`sanitize_external_data`), và bao dữ liệu ngoài trong delimiter (`<<<DOCUMENT_DATA_START>>>`, `<<<ATTACHED_DOCUMENT_PREVIEW_DATA>>>`) kèm chỉ thị coi tài liệu là dữ liệu thụ động. | **PASS** |
| 8 | **Cách ly dữ liệu theo phiên (`session_id`)** | Qdrant luôn lọc cứng `FieldCondition(key="session_id", ...)`; Neo4j ghi bằng `MERGE` gắn `(session_id, ref_id)` và truy vấn lọc theo `session_id`; PostgreSQL dùng khóa chính/ngoại theo `session_id`. | **PASS** |
| 9 | **Vệ sinh nhật ký (Log Hygiene)** | Quét toàn bộ lệnh `logger.*` trong `backend/app/`: **0 dòng** ghi `api_key`, `password`, hay bí mật cấu hình. `audit_logger.py` chỉ ghi metadata cấu trúc (`session_id`, `node`, `event`, `status`, `latency_ms`, `tokens_used`). | **PASS** |
| 10 | **Kiểm tra phụ thuộc & Container Hardening** | Đã chạy `npm audit --omit=dev` trên `frontend/` → phát hiện và vá 2 lỗ hổng mức High trong `react-router` (`GHSA-2rq8-3rm6-2w8f`, `GHSA-qhgm-jj2j-75wj`) bằng `npm audit fix` (kết quả sau vá: **0 vulnerabilities**). `ruff` quy tắc bảo mật `S` (Bandit): **0 lỗi**. `backend/Dockerfile` chạy bằng user không phải root (`USER mowsis`). | **PASS** |

## 2. Lưu ý Quyền riêng tư khi dùng API Free Tier (Mục 14 trong `docs/plan.md`)
- Khi chạy với Google AI Studio Free Tier (`LLM_PROVIDER=gemini`), điều khoản miễn phí của Google cho phép nhà cung cấp sử dụng dữ liệu đầu vào để cải thiện sản phẩm; người dùng cần tránh tải lên tài liệu PDF nội bộ chưa công bố ở gói miễn phí và nên chuyển sang gói trả phí (Pay-as-you-go / Vertex AI / Claude API thương mại) khi xử lý bản thảo nhạy cảm.
