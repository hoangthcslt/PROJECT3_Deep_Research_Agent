# Kịch bản UAT thủ công — Mowsis Deep Research Agent (W5-8)

Tài liệu kiểm thử chấp nhận người dùng (UAT) cho toàn bộ giao diện Web 4 màn hình, 3 điểm ngắt HITL, xuất tài liệu và đồ thị tri thức. Có thể chạy hoàn toàn offline (chế độ Demo FakeLLM, **không cần Docker Desktop hay API key**) hoặc chạy với dữ liệu thật.

---

## 1. Chuẩn bị môi trường chạy

### Chế độ Demo offline (khuyên dùng cho UAT nhanh / không tốn quota)
```powershell
# Terminal 1 — Backend Demo (FakeLLM + MemorySaver, cổng 8000)
backend\.venv\Scripts\python scripts/run_demo_backend.py

# Terminal 2 — Frontend Vite (cổng 5173)
cd frontend
npm.cmd run dev
```
Mở trình duyệt tại `http://localhost:5173`.

### Chế độ chạy thật (khi cần kiểm thử tích hợp thực tế)
```powershell
docker compose --env-file backend/.env up -d postgres qdrant
backend\.venv\Scripts\python scripts/check_env.py
# Terminal 1: cd backend; .\.venv\Scripts\uvicorn app.main:app --reload --port 8000
# Terminal 2: cd frontend; npm.cmd run dev
```

---

## 2. Danh sách kịch bản UAT

| ID | Kịch bản | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|
| **UAT-01** | **Validate đầu vào (UC-01)** | 1. Để trống ô đề tài và bấm `Bắt đầu nghiên cứu`.<br>2. Nhập `Từ năm = 2026`, `Đến năm = 2020`, bấm gửi.<br>3. Chọn tệp không phải `.pdf` (hoặc tệp `.pdf` giả mạo đổi đuôi). | 1. Ô đề tài báo viền đỏ và hiện thông báo lỗi `không được để trống`.<br>2. Báo lỗi khoảng năm không hợp lệ.<br>3. Tệp sai định dạng / sai chữ ký `%PDF-` bị từ chối rõ ràng. |
| **UAT-02** | **Luồng thành công trọn 4 màn hình & 3 HITL** | 1. Nhập đề tài CNTT hợp lệ, chọn độ sâu `Standard`, năm `2023–2026`, bấm `Bắt đầu nghiên cứu`.<br>2. Tại **HITL 1**: chỉnh sửa câu hỏi phụ #1 (hoặc thêm/xóa giữ 3–5 câu), bấm `Lưu chỉnh sửa & Tiếp tục`.<br>3. Tại **HITL 2**: bỏ chọn 1 nguồn, kiểm tra bộ đếm giảm, bấm `Chọn tất cả`, bấm `Xác nhận đọc sâu`.<br>4. Tại **HITL 3**: kiểm tra bản nháp Markdown + bảng so sánh, bấm `Phê duyệt & Xuất bản`.<br>5. Bấm `Mở báo cáo chi tiết`. | - Thanh tiến trình, stepper 6 bước, nhật ký thời gian thực và thanh ngân sách token cập nhật mượt qua WebSocket.<br>- Mỗi modal HITL chỉ mở khi phiên dừng đúng trạng thái (`WAITING_*`) và đóng ngay sau khi gửi.<br>- Trạng thái chuyển `COMPLETED`, hiển thị Độ phủ (`Coverage Score`) và banner thành công. |
| **UAT-03** | **Báo cáo, Popover trích dẫn & Xuất tệp (UC-08, UC-11)** | 1. Trên màn hình `/report/{id}`, kiểm tra Mục lục bên trái (5 phần).<br>2. Bấm vào thẻ trích dẫn `[REF_1]`.<br>3. Lần lượt bấm `Markdown (.md)`, `PDF (.pdf)`, `BibTeX (.bib)`. | 1. Báo cáo render đầy đủ bảng GFM và heading khớp Mục lục.<br>2. Popover trích dẫn mở ra hiển thị tiêu đề, tác giả, năm, DOI và nút mở nguồn gốc; đóng được bằng `×`.<br>3. Tải về đủ 3 tệp `.md`, `.pdf` (hiển thị đúng tiếng Việt UTF-8), `.bib` (`@article`/`@misc` hợp lệ). |
| **UAT-04** | **Đồ thị tri thức Neo4j (UC-09)** | 1. Bấm `Đồ thị tri thức` từ báo cáo.<br>2. Thử lọc `Source`, `Concept`, `Author`, `Finding`, `Tất cả`.<br>3. Gõ từ khóa vào ô tìm kiếm, thử phóng to/thu nhỏ, bấm vào một nút trên đồ thị.<br>4. *(Tùy chọn)* Đặt `ENABLE_NEO4J=false` và tải lại màn hình đồ thị. | 1. Canvas đồ thị hiển thị nút và cạnh có mũi tên, không lỗi.<br>2. Lọc nút không làm treo đồ thị (các cạnh lơ lửng tự ẩn).<br>3. Click nút mở Drawer chi tiết thuộc tính + quan hệ láng giềng.<br>4. Khi `ENABLE_NEO4J=false`, hiển thị thẻ thông báo pluggable thân thiện và link quay lại báo cáo. |
| **UAT-05** | **Luồng hủy phiên (Cancel)** | 1. Tạo phiên mới, chờ đến **HITL 1**, bấm `Hủy`.<br>2. Tạo phiên thứ hai, duyệt HITL 1, chờ đến **HITL 2**, bấm `Hủy phiên`. | - Modal đóng, trạng thái chuyển `CANCELLED`.<br>- Hiển thị banner `Phiên đã bị hủy bởi người dùng.` và ẩn nút `Hủy phiên`.<br>- `GET /api/v1/research/{id}` trả về `status: "CANCELLED"`. |
| **UAT-06** | **Vòng viết lại HITL 3 & giới hạn 2 lần (UC-14)** | 1. Đi qua HITL 1 & HITL 2 tới **HITL 3** (`0 / 2`).<br>2. Bấm `Yêu cầu viết lại`, để trống phản hồi và bấm gửi.<br>3. Chọn mục cần sửa, nhập phản hồi lần 1 và gửi.<br>4. Khi modal mở lại (`1 / 2`), nhập phản hồi lần 2 và gửi.<br>5. Khi modal mở lại (`2 / 2`), kiểm tra nút `Yêu cầu viết lại` rồi bấm `Phê duyệt & Xuất bản`. | - Phản hồi trống bị chặn với thông báo lỗi.<br>- Lần 1 & lần 2 sinh lại bản nháp có cập nhật theo phản hồi và tăng bộ đếm `1 / 2` → `2 / 2`.<br>- Ở `2 / 2`, nút `Yêu cầu viết lại` bị vô hiệu hóa (`disabled`).<br>- Báo cáo xuất bản lưu giữ nội dung đã hiệu chỉnh. |
| **UAT-07** | **Khôi phục phiên khi tải lại trang / rớt WebSocket (W5-2)** | 1. Tạo phiên, dừng tại **HITL 1**.<br>2. Nhấn `F5` tải lại trình duyệt. | - Trạng thái `WAITING_PLAN_APPROVAL`, nhật ký sự kiện và modal HITL 1 được khôi phục đầy đủ, tiếp tục duyệt được bình thường. |

---

## 3. Tự động hóa kiểm thử (Playwright E2E)

Các kịch bản cốt lõi (`UAT-01` → `UAT-07`) đã được tự động hóa bằng Playwright trong [`backend/tests/e2e/test_research_e2e.py`](../backend/tests/e2e/test_research_e2e.py) và chạy tự động trên GitHub Actions (`.github/workflows/ci.yml`, job `e2e-playwright`).

Lệnh chạy cục bộ:
```powershell
cd backend
.\.venv\Scripts\pytest -m e2e
```
