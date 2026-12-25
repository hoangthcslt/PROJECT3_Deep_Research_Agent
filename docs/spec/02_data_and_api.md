# 02. DỮ LIỆU, API, SỰ KIỆN, CẤU HÌNH

## PostgreSQL
- `users(user_id PK, email, full_name, avatar_url, created_at)`
- `user_preferences(preference_id PK, user_id FK, negative_domains JSONB, disliked_patterns JSONB, preferred_types JSONB, min_citation_count)`
- `research_sessions(session_id PK, user_id FK null, user_query, depth_level, year_from, year_to, status, loop_count, rewrite_count, tokens_used, active_seconds, created_at, updated_at)`
- `sources(source_id PK, session_id FK, ref_id 'REF_X', title, url, doi, year, citation_count, tier 1-3, source_type paper|webpage|uploaded_pdf, approved bool)`
- `source_feedback(feedback_id PK, user_id FK, source_id FK, reason, rule_json JSONB, created_at)`
- `checkpoints`: do `PostgresSaver.setup()` tạo (thread_id = session_id)
- `final_reports(report_id PK, session_id FK, markdown_content, citations_json JSONB, evaluation_scores JSONB)`
Migration bằng Alembic.

## Qdrant
Collection `research_knowledge_base`: vector 768, cosine. Payload: `session_id, source_id, source_type, chunk_id, chunk_index, original_index, section_path, section_priority, has_table, text, title, url`. Tạo payload index trên `session_id` và `source_id`; luôn lọc theo `session_id` khi truy vấn.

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
| POST | `/api/v1/research/upload-pdf` | 01 | Upload PDF (`<= 25 MB`, `%PDF-`); `session_id` tùy chọn (upload-first lưu `_pending` trả `file_id`, hoặc gắn trực tiếp vào phiên đã tạo) |
| POST | `/api/v1/research/start` | 01 | Tạo phiên (`question <= 2000`, `depth`, `year_from/year_to`, `urls`, `uploaded_file_ids`, `research_goal`, `auto_approve_plan`, `output_language`) |
| GET | `/api/v1/research/{id}` | 04 | Trạng thái phiên & snapshot `pending_interrupt` |
| WS | `/ws/{session_id}` | 04 | Stream sự kiện v1 (hỗ trợ `?last_event_id=N` để replay; đóng mã `4404` nếu phiên không tồn tại) |
| POST | `/api/v1/research/{id}/resume` | 03,12,14 | Resume sau interrupt: `approve` (+ `selected_version`, `selected_language`), `modify` (+ `plan`), `replan` (+ `feedback`, tối đa 1 lần), `rewrite` (+ `feedback`, `sections`, `rewrite_mode: rewrite_only\|re_search`), `cancel` |
| POST | `/api/v1/research/{id}/translate` | 08,14 | Dịch báo cáo song ngữ `vi`/`en` (Protected-Token chỉ dịch Mục 1–4, kiểm chứng song ánh `[^REF_X]`, cache RAM + SQLite bền vững theo `sha256(source_markdown)`, yêu cầu dư `>= 8,000` token) |
| POST | `/api/v1/research/{id}/cancel` | 03,12,14 | Hủy phiên |
| GET | `/api/v1/research/{id}/report` | 08 | Báo cáo + trích dẫn + điểm đánh giá |
| GET | `/api/v1/research/{id}/export?format=md\|pdf\|bib[&lang=vi\|en]` | 08,11 | Xuất `.md`, `.pdf` (UTF-8 tiếng Việt), `.bib` |
| GET | `/api/v1/research/{id}/graph` | 09 | Nút/cạnh (`{enabled:false}` nếu Neo4j tắt) |
| GET | `/api/v1/graph/node/{node_id}` | 09 | Chi tiết nút & láng giềng |
| POST | `/auth/google` *(mở rộng W5-6)* | 10 | Đổi code lấy phiên đăng nhập |
| GET,PUT | `/me/preferences` *(mở rộng W5-6)* | 10 | Sở thích |
| POST | `/me/feedback` *(mở rộng W5-6)* | 13 | Phản hồi "Không thích" |

Mã lỗi: 422 dữ liệu sai/spam/quá độ dài; 404 chưa có tài nguyên; 409 hết lượt replan/viết lại hoặc không đủ ngân sách (`re_search` < 20k, `translate` < 8k); 429 vượt rate limit; 503 dịch vụ phụ thuộc (Neo4j) lỗi.

## Sự kiện WebSocket
Khung: `{"v":1,"event_id":int,"session_id":"uuid","type":"...","ts":"ISO8601","payload":{}}`.
Loại: `PLAN_CREATED, WAITING_APPROVAL, SEARCHING, PAPERS_FOUND, WAITING_SOURCE_CURATION, READING, NODE_STARTED, THOUGHT_DELTA, NODE_COMPLETED, TOKEN_USAGE, WAITING_REPORT_APPROVAL, RESEARCH_COMPLETED, ERROR`.

## Trạng thái chia sẻ `DeepResearchState`
`session_id, research_question, normalized_topic, depth, year_range, user_uploaded_files, priority_urls, output_language, research_goal, research_domain, scope_status, scope_warning, auto_approve_plan, plan_feedback, replan_count, research_plan, plan_approved, sources, approved_source_ids, documents, findings, entities, coverage_score, sub_question_scores, knowledge_gaps, loop_count, max_loops, report, report_draft, final_report, report_language, report_approved, review_feedback, rewrite_count, max_rewrites, rewrite_sections, rewrite_warning, draft_history, targeted_re_search_active, targeted_re_search_queries, citation_audit, tokens_used, input_tokens, output_tokens, status, errors`.

## Cấu hình `.env` (không commit)
`LLM_PROVIDER (gemini|claude|openai), GOOGLE_API_KEY, GEMINI_MODEL, CLAUDE_API_KEY (tùy chọn), CLAUDE_MODEL, CLAUDE_JUDGE_MODEL, OPENAI_API_KEY (tùy chọn), OPENAI_MODEL, OPENAI_REASONING_EFFORT, OPENAI_BASE_URL, EMBEDDING_PROVIDER (gemini|openai), OPENAI_EMBEDDING_MODEL, EMBEDDING_MODEL=gemini-embedding-001, EMBEDDING_DIM=768, TAVILY_API_KEY, SEMANTIC_SCHOLAR_API_KEY (tùy chọn), POSTGRES_*, QDRANT_URL, QDRANT_COLLECTION, NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE, ENABLE_NEO4J, SESSION_TOKEN_BUDGET=150000, MAX_LOOPS=3, MAX_REWRITES=2, SESSION_TIMEOUT_SECONDS=300, MAX_TAVILY_CALLS=4, MAX_SCHOLAR_CALLS=6, MAX_DOCUMENTS_TO_READ=8, PDF_MAX_CHUNKS=12, STRICT_IT_DOMAIN=true, API_RATE_LIMIT_PER_MINUTE=60`.
Tên model LLM/embedding luôn đọc từ cấu hình, gọi qua lớp trừu tượng; không hardcode.
