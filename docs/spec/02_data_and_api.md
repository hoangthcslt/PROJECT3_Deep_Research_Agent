# 02. DỮ LIỆU, API, SỰ KIỆN, CẤU HÌNH

## PostgreSQL
- `users(user_id PK, email, full_name, avatar_url, created_at)`
- `user_preferences(preference_id PK, user_id FK, negative_domains JSONB, disliked_patterns JSONB, preferred_types JSONB, min_citation_count)`
- `research_sessions(session_id PK, user_id FK null, user_query, depth_level, year_from, year_to, status, loop_count, rewrite_count, tokens_used, created_at, updated_at)`
- `sources(source_id PK, session_id FK, ref_id 'REF_X', title, url, doi, year, citation_count, tier 1-3, source_type paper|webpage|uploaded_pdf, approved bool)`
- `source_feedback(feedback_id PK, user_id FK, source_id FK, reason, rule_json JSONB, created_at)`
- `checkpoints`: do `PostgresSaver.setup()` tạo (thread_id = session_id)
- `final_reports(report_id PK, session_id FK, markdown_content, citations_json JSONB, evaluation_scores JSONB)`
Migration bằng Alembic.

## Qdrant
Collection `research_knowledge_base`: vector 768, cosine. Payload: `session_id, source_id, source_type, chunk_id, text, title, url`. Tạo payload index trên `session_id`; luôn lọc theo `session_id` khi truy vấn.

## Neo4j (chỉ khi ENABLE_NEO4J=true)
Nút: `Concept{name,description}`, `Source{source_id,session_id,ref_id,title,url,year}`, `Author{name,author_id}`, `Finding{claim,session_id,confidence}`.
Quan hệ: `AUTHORED`, `CITES`, `DISCUSSES`, `EXTRACTED_FROM`, `SUPPORTS`, `CONTRADICTS`. Ghi bằng `MERGE` (idempotent).
```cypher
CREATE CONSTRAINT source_key IF NOT EXISTS FOR (s:Source) REQUIRE (s.session_id, s.ref_id) IS UNIQUE;
CREATE CONSTRAINT author_id IF NOT EXISTS FOR (a:Author) REQUIRE a.author_id IS UNIQUE;
CREATE CONSTRAINT concept_name IF NOT EXISTS FOR (c:Concept) REQUIRE c.name IS UNIQUE;
```
Không dùng `Source.source_id` hay `Author.name` làm khóa duy nhất toàn cục.

## REST + WebSocket
| Method | Path | UC | Chức năng |
|---|---|---|---|
| POST | `/research/start` | 01 | Tạo phiên (query, depth, year, pdf) |
| WS | `/ws/{session_id}` | 04 | Stream sự kiện (hỗ trợ `last_event_id` để replay) |
| POST | `/research/{id}/resume` | 03,12,14 | Resume sau interrupt, body `{action, ...}`: kế hoạch đã sửa / `approved_source_ids` / `approve` / `rewrite`+`feedback`+`sections` |
| POST | `/research/{id}/cancel` | 03,12,14 | Hủy phiên |
| GET | `/research/{id}/report` | 08 | Báo cáo + trích dẫn |
| GET | `/research/{id}/export?format=md\|pdf\|bib` | 08,11 | Xuất |
| GET | `/research/{id}/graph` | 09 | Nút/cạnh (`{enabled:false}` nếu Neo4j tắt) |
| GET | `/graph/node/{node_id}` | 09 | Chi tiết nút |
| POST | `/auth/google` | 10 | Đổi code lấy phiên đăng nhập |
| GET,PUT | `/me/preferences` | 10 | Sở thích |
| POST | `/me/feedback` | 13 | Phản hồi "Không thích" |

Mã lỗi: 422 dữ liệu sai; 404 chưa có tài nguyên; 409 hết lượt viết lại/trần ngân sách; 503 dịch vụ phụ thuộc (Neo4j) lỗi.

## Sự kiện WebSocket
Khung: `{"v":1,"event_id":int,"session_id":"uuid","type":"...","ts":"ISO8601","payload":{}}`.
Loại: `PLAN_CREATED, WAITING_APPROVAL, SEARCHING, PAPERS_FOUND, WAITING_SOURCE_CURATION, READING, NODE_STARTED, THOUGHT_DELTA, NODE_COMPLETED, TOKEN_USAGE, WAITING_REPORT_APPROVAL, RESEARCH_COMPLETED, ERROR`.

## Trạng thái chia sẻ `DeepResearchState`
`session_id, research_question, depth, year_range, research_plan, approved_source_ids, documents, findings, coverage_score, loop_count, tokens_used, rewrite_count, review_feedback, report`.

## Cấu hình `.env` (không commit)
`GOOGLE_API_KEY, GEMINI_MODEL, EMBEDDING_MODEL=gemini-embedding-001, EMBEDDING_DIM=768, TAVILY_API_KEY, SEMANTIC_SCHOLAR_API_KEY (tùy chọn), POSTGRES_*, NEO4J_USER, NEO4J_PASSWORD, ENABLE_NEO4J, SESSION_TOKEN_BUDGET=150000, MAX_LOOPS=3, MAX_REWRITES=2, SESSION_TIMEOUT_SECONDS=300`.
Tên model LLM/embedding luôn đọc từ cấu hình, gọi qua lớp trừu tượng; không hardcode.
