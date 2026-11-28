# 03. THAY ĐỔI SO VỚI BÁO CÁO/PLAN CŨ (ĐỌC FILE NÀY NẾU BẠN ĐANG THEO TÀI LIỆU CŨ)

Báo cáo mới và plan mới **thay thế** `docs/PROJECT_DETAILED_REPORT.md` và kế hoạch Tuần 3 cũ. Khi mâu thuẫn, ưu tiên `docs/spec/*` và `docs/plan.md`. Cần đối chiếu scaffold hiện có (35 file backend, 10 file frontend) và sửa các điểm sau.

## Thay đổi chức năng
| # | Cũ | Mới | Việc cần làm trong scaffold |
|---|---|---|---|
| 1 | HITL 1 (+HITL 2) | **3 điểm ngắt**: HITL1 duyệt kế hoạch, HITL2 chọn nguồn, **HITL3 review báo cáo** (phê duyệt / viết lại tối đa 2 lần / hủy) | Thêm node `report_review`, trạng thái `WAITING_REPORT_APPROVAL`, `rewrite_count`, `review_feedback`, modal giao diện, hành động `rewrite` ở `/resume` |
| 2 | HITL nằm trong node tạo nội dung | Mỗi HITL là node riêng | Tách `plan_approval`, `source_curation`, `report_review` khỏi planner/searcher/synthesizer |
| 3 | 11 UC | **14 UC**: thêm UC-12 (HITL2), UC-13 (phản hồi nguồn, học sở thích), UC-14 (HITL3) | Xem `01_use_cases.md` |
| 4 | "Trợ lý cá nhân hóa qua Gmail" | Đăng nhập **Google OAuth2** (không đọc Gmail) | Đổi tên/logic UC-10 |
| 5 | Citation "100% HTTP 200" | Hợp lệ = truy cập được (2xx/3xx sau redirect, GET dự phòng) + DOI resolve + `evidence` nằm trong chunk nguồn | Viết lại `citation_guard.py` |

## Thay đổi kỹ thuật
| # | Cũ | Mới |
|---|---|---|
| 6 | `EMBEDDING_MODEL=models/text-embedding-005` | `gemini-embedding-001`, 768 chiều (`output_dimensionality`); `text-embedding-004` đã ngừng. Model LLM cấu hình qua `.env`, kiểm tra bằng `check_env.py` |
| 7 | Giá Gemini "$0.075/1M token", chi phí $0.02-0.05/phiên | Giá tham khảo Gemini 2.5 Flash ~ $0.30 vào / $2.50 ra mỗi 1M token; mục tiêu **<= $0.10/phiên** (ước tính, đo ở Tuần 6) |
| 8 | Neo4j: `Source.source_id` và `Author.name` UNIQUE | Khóa ghép `(session_id, ref_id)` cho Source, `author_id` cho Author |
| 9 | PostgreSQL ít bảng | Thêm `sources`, `source_feedback`; `research_sessions` thêm `year_from, year_to, loop_count, rewrite_count, tokens_used` |
| 10 | Test gọi API thật, "pytest 100%" | Tách `unit` (không mạng) / `integration` (`@pytest.mark.integration`, chạy tay) / `e2e`; CI chỉ chạy unit |
| 11 | Không nói tới bảo vệ | Chống SSRF cho `read_url`, chống prompt injection, giới hạn upload |
| 12 | "Lưu trữ 100% cục bộ" | PDF và vector lưu cục bộ, nhưng nội dung vẫn gửi tới API Gemini (free tier có thể bị Google dùng để cải thiện sản phẩm) |
| 13 | Mật khẩu/đường dẫn trong tài liệu | Mọi bí mật trong `.env`, không commit |
| 14 | Windows + PostgresSaver async | Dùng `WindowsSelectorEventLoopPolicy` hoặc PostgresSaver đồng bộ trong threadpool |

## Việc đầu tiên của agent
1. Đọc `AGENTS.md`, rồi `00_overview.md` và `02_data_and_api.md`.
2. Rà scaffold, lập **bảng chênh lệch** (file/hàm hiện có so với spec) theo mẫu dưới, **chưa sửa code**.
3. Đề xuất danh sách task migration, chờ người dùng duyệt, rồi thực hiện theo `docs/plan.md`.

### Mẫu bảng chênh lệch
| Thành phần | File hiện tại | Spec yêu cầu | Chênh lệch | Task đề xuất |
|---|---|---|---|---|
