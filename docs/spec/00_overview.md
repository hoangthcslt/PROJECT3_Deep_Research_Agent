# 00. TỔNG QUAN HỆ THỐNG (bản rút gọn từ báo cáo)

## Bài toán
Agent tự chủ khảo sát tài liệu khoa học CNTT: phân rã đề tài -> tìm đa nguồn (Semantic Scholar, Tavily) -> đọc PDF/web -> trích xuất Claim/Evidence -> phản tư lấp lỗ hổng -> tổng hợp báo cáo Markdown 5 phần có trích dẫn `[^REF_X]`. Nguyên tắc cứng: **No Citation, No Claim**, không bịa nguồn.

Đầu vào: query, depth (`quick`=1 vòng, `standard`=2, `deep`=3), khoảng năm, PDF tùy chọn.
Đầu ra: ResearchPlan (3-5 câu hỏi phụ), báo cáo Markdown + BibTeX, đồ thị tri thức Neo4j (tùy chọn), xuất .md/.pdf/.bib.

## Kiến trúc
Modular monolith FastAPI (`api/ graph/ tools/ services/ guardrails/ models/`) + LangGraph state machine + WebSocket streaming sự kiện. Frontend React 18 + TS + Vite. Lưu trữ: PostgreSQL (phiên, checkpoint, báo cáo), Qdrant (vector 768 chiều, cosine), Neo4j (đồ thị, pluggable qua `ENABLE_NEO4J`). Docker Compose.

## Đồ thị LangGraph (7 node xử lý + 3 node HITL)
```
START -> planner -> plan_approval (HITL1, interrupt)
      -> searcher -> source_curation (HITL2, interrupt)
      -> reader -> extractor -> kg_builder (bỏ qua nếu ENABLE_NEO4J=false)
      -> reflector --[coverage<0.75 và loop<3]--> searcher
                   --[đủ thông tin hoặc loop=3]--> synthesizer
      -> report_review (HITL3, interrupt)
           --[viết lại, rewrite_count<2]--> synthesizer
           --[phê duyệt]--> END (COMPLETED)   --[hủy]--> CANCELLED
```
Quy tắc: mỗi HITL là **node riêng** đặt sau node tạo nội dung (khi resume node chạy lại từ đầu, không được gọi LLM lặp). Cần checkpointer (PostgresSaver; MemorySaver cho test). HITL 2 và HITL 3 có thể tắt bằng cấu hình (tắt HITL 3: synthesizer xong thì COMPLETED).

## Trạng thái phiên (`research_sessions.status`)
`INITIALIZED, PLANNING, WAITING_PLAN_APPROVAL, SEARCHING, WAITING_SOURCE_CURATION, READING, EXTRACTING, REFLECTING, SYNTHESIZING, WAITING_REPORT_APPROVAL, COMPLETED, FAILED, CANCELLED`. Từ mọi trạng thái xử lý có thể sang `FAILED` (lỗi không phục hồi hoặc chạm SessionBudget).

## Ngân sách và guardrails
- `SessionBudget`: 150000 token/phiên, tối đa 3 vòng lặp, tối đa 2 lần viết lại (HITL3), timeout 300 s; kiểm tra trước mỗi lần gọi LLM; chạm trần -> `FAILED`.
- Citation Guard: mỗi luận điểm phải có `[^REF_X]`; `evidence` phải nằm trong chunk nguồn; URL truy cập được (HEAD rồi GET dự phòng, chấp nhận 2xx/3xx sau redirect; DOI phải resolve); luận điểm vi phạm bị viết lại hoặc loại.
- Content Safety + chống prompt injection: nội dung web/PDF là dữ liệu, không phải chỉ dẫn.
- Rate limit: `aiolimiter` (Semantic Scholar 1 req/s), `tenacity` backoff, cache SQLite.
- `read_url`: chặn IP riêng/loopback (SSRF), giới hạn kích thước, timeout, kiểm tra content-type. Upload PDF: MIME thật, <= 25 MB.

## Chỉ tiêu (là MỤC TIÊU, chưa phải kết quả đo)
Faithfulness >= 95%; link trích dẫn hợp lệ 100% (theo định nghĩa của Citation Guard); TTFT qua WebSocket <= 2 s; phiên Standard 3-5 phút; chi phí <= $0.10/phiên; SRR >= 85%; ANL 1.8-2.5 vòng.

## Bộ benchmark (TC01-TC10)
TC01 so sánh LangGraph/CrewAI/AutoGen; TC02 Multi-Head Attention; TC03 DPO vs PPO; TC04 Qdrant vs Milvus 10M vectors; TC05 PINNs huyết động học; TC06 EU AI Act và startup VN; TC07 đánh giá tính mới của PDF; TC08 fact-check DeepSeek-V3; TC09 bảng benchmark phần cứng trong PDF; TC10 đề tài không có nghiên cứu (agent phải từ chối bịa, dừng sau 2 vòng).
