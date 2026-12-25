# 00. TỔNG QUAN HỆ THỐNG (bản rút gọn từ báo cáo)

## Bài toán
Agent tự chủ khảo sát tài liệu khoa học CNTT: phân rã đề tài -> tìm đa nguồn (Semantic Scholar, Tavily) -> đọc PDF/web -> trích xuất Claim/Evidence -> phản tư lấp lỗ hổng -> tổng hợp báo cáo Markdown 5 phần có trích dẫn `[^REF_X]`. Nguyên tắc cứng: **No Citation, No Claim**, không bịa nguồn.

Đầu vào: query (`5..2000` ký tự), depth (`quick`=1 vòng, `standard`=2, `deep`=3), mục tiêu khảo sát (`research_goal`: `overview|technical|critical`), ngôn ngữ báo cáo (`output_language`: `auto|vi|en`), cờ `auto_approve_plan`, khoảng năm, URL ưu tiên, PDF tùy chọn (upload-first trước `/start` để Planner đọc khung cấu trúc ngay vòng 0).
Đầu ra: ResearchPlan (3-5 câu hỏi phụ kèm `rationale` theo ngôn ngữ người dùng & `normalized_topic`), báo cáo Markdown song ngữ `ENG/VIE` + BibTeX, đồ thị tri thức Neo4j (tùy chọn), xuất `.md`/`.pdf` (UTF-8 tiếng Việt)/`.bib`.

## Kiến trúc
Modular monolith FastAPI (`api/ graph/ tools/ services/ guardrails/ models/`) + LangGraph state machine + WebSocket streaming sự kiện. Frontend React 19 + TS + Vite. Lưu trữ: PostgreSQL (phiên, checkpoint, báo cáo), Qdrant (vector 768 chiều, cosine), Neo4j (đồ thị, pluggable qua `ENABLE_NEO4J`). Docker Compose.

## Đồ thị LangGraph (7 node xử lý + 3 node HITL)
```
START -> planner -> plan_approval (HITL1, interrupt; hoặc auto_approve nếu bật & không có scope_warning)
           ▲            |--[replan, tối đa 1 lần]──┘
           └────────────┘
      -> searcher -> source_curation (HITL2, interrupt; tự pass trong targeted re-search)
      -> reader (chunking cấu trúc giữ bảng + ưu tiên Results) -> extractor -> kg_builder (bỏ qua nếu ENABLE_NEO4J=false)
      -> reflector --[coverage<0.75 và loop<3 và không phải targeted re-search]--> searcher
                   --[đủ thông tin hoặc loop=3 hoặc xong 1 mini-loop re-search]--> synthesizer (Surgical Section Edit + Python References + Graceful Budget Fallback)
      -> report_review (HITL3, interrupt; hỗ trợ Rollback v0/v1/v2 & dịch song ngữ có cache)
           --[rewrite_only, rewrite_count<2]--> synthesizer
           --[re_search, rewrite_count<2 & dư>=20k token]--> searcher (1 mini-loop <=2 query, <=3 nguồn/doc)
           --[phê duyệt]--> END (COMPLETED)   --[hủy]--> CANCELLED
```
Quy tắc: mỗi HITL là **node riêng** đặt sau node tạo nội dung (khi resume node chạy lại từ đầu, không được gọi LLM lặp). Cần checkpointer (PostgresSaver; MemorySaver cho test). HITL 2 và HITL 3 có thể tắt bằng cấu hình (tắt HITL 3: synthesizer xong thì COMPLETED).

## Trạng thái phiên (`research_sessions.status`)
`INITIALIZED, PLANNING, WAITING_PLAN_APPROVAL, SEARCHING, WAITING_SOURCE_CURATION, READING, EXTRACTING, REFLECTING, SYNTHESIZING, WAITING_REPORT_APPROVAL, COMPLETED, FAILED, CANCELLED`. Từ mọi trạng thái xử lý có thể sang `FAILED` (lỗi không phục hồi hoặc chạm SessionBudget; riêng lúc rewrite HITL 3 chạm ngân sách/lỗi LLM sẽ giữ nguyên bản nháp hợp lệ trước đó và quay về `WAITING_REPORT_APPROVAL` kèm cảnh báo).

## Ngân sách và guardrails
- `SessionBudget`: 150000 token/phiên, tối đa 3 vòng lặp, tối đa 2 lần viết lại (HITL3), tối đa 1 lượt đề xuất lại kế hoạch (`replan`, HITL1), timeout 300 s tính trên thời gian agent thực sự chạy (đồng hồ dừng khi chờ người dùng ở HITL 1/2/3, lưu `research_sessions.active_seconds` để giữ qua lần khởi động lại); kiểm tra trước mỗi lần gọi LLM; chạm trần -> `FAILED` (ngoại lệ graceful fallback khi đang rewrite HITL 3). `re_search` yêu cầu dư >= 20,000 token; `/translate` yêu cầu dư >= 8,000 token; `repair_pass` chỉ chạy khi dư >= 8,000 token (ngược lại dùng `prune_uncited` xác định).
- Input & Domain Guardrail 2 tầng: (1) Tiền kiểm xác định 0 đồng API (`<= 2000` ký tự, chặn spam/lặp ký tự, `< 2` từ có nghĩa, nội dung độc hại, sanitize delimiter `<<<`/`>>>`, chặn PDF scan/rỗng `< 50` ký tự); (2) Phân loại `scope_status` (`in_scope`, `interdisciplinary_it`, `out_of_domain`, `non_research`) và `attached_pdf_status` (`no_pdf`, `relevant`, `irrelevant`, `non_it`) ngay trong Planner (cờ `STRICT_IT_DOMAIN` chặn hay cảnh báo vàng đề tài/PDF ngoài phạm vi; luôn cho phép liên ngành CNTT).
- Citation Guard + Deterministic References: mỗi luận điểm phải có `[^REF_X]`; `evidence` phải nằm trong chunk nguồn; URL truy cập được (HEAD rồi GET dự phòng, chấp nhận 2xx/3xx sau redirect và bot-gate 401/403/406/429/503; DOI phải resolve; cache LRU+TTL giới hạn); luận điểm vi phạm bị viết lại hoặc loại (giữ nguyên dấu thập phân/domain/từ viết tắt); Mục 5 Tài liệu Tham khảo được Python tái dựng tất định theo đúng thẻ `[^REF_X]` xuất hiện trong Mục 1–4 (**0 orphan citations**); dịch song ngữ kiểm chứng song ánh 100% thẻ `[^REF_X]`.
- Content Safety + chống prompt injection: nội dung web/PDF và phản hồi người dùng (`<<<REVIEWER_FEEDBACK_START>>>`, `<<<USER_PLAN_GUIDANCE_START>>>`) đều là dữ liệu thụ động, chống sycophancy.
- Chunking cấu trúc (CPU): lọc `References` cuối bài, tách giữ nguyên bảng Markdown (lặp lại 2 dòng header khi bảng dài), tiền tố `[Source: Title (Year) | Section: ...]`, chấm điểm ưu tiên `Abstract`/`Results`/`Tables`/`Method`/`Conclusion` (`max_chunks=6` cho web/search, `PDF_MAX_CHUNKS=12` cho PDF tải lên), và `extract_structural_preview` (`<= 3000` ký tự) cho Planner.
- Rate limit: `aiolimiter` (Semantic Scholar 1 req/s), `tenacity` backoff, cache SQLite.
- `read_url`: chặn IP riêng/loopback (SSRF), giới hạn kích thước, timeout, kiểm tra content-type. Upload PDF: MIME thật, <= 25 MB (hỗ trợ upload-first trước `/start` qua `_pending` + `uploaded_file_ids`).

## Chỉ tiêu (là MỤC TIÊU, chưa phải kết quả đo)
Faithfulness >= 95%; link trích dẫn hợp lệ 100% (theo định nghĩa của Citation Guard); TTFT qua WebSocket <= 2 s; phiên Standard 3-5 phút; chi phí <= $0.10/phiên; SRR >= 85%; ANL 1.8-2.5 vòng.

## Bộ benchmark (TC01-TC10)
TC01 so sánh LangGraph/CrewAI/AutoGen; TC02 Multi-Head Attention; TC03 DPO vs PPO; TC04 Qdrant vs Milvus 10M vectors; TC05 PINNs huyết động học; TC06 EU AI Act và startup VN; TC07 đánh giá tính mới của PDF; TC08 fact-check DeepSeek-V3; TC09 bảng benchmark phần cứng trong PDF; TC10 đề tài không có nghiên cứu (agent phải từ chối bịa, dừng sau 2 vòng).
