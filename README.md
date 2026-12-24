# KiotViet API Studio (Retail • FnB • Salon • Hotel)

Công cụ test **KiotViet Public API** dạng Postman chạy trực tiếp trên trình duyệt cho nhân sự nội bộ (NS), deploy miễn phí trên **Vercel** (không cần server riêng, không bị sleep).

## Hỗ trợ 3 ngành hàng
- **Retail** (`https://public.kiotapi.com` — OAuth2 `PublicApi.Access`)
- **FnB** (`https://publicfnb.kiotapi.com` — OAuth2 `PublicApi.Access.FNB`)
- **Salon** (`https://api-integration-booking.kiotviet.vn` — Header `PublicApiKey`)
- **Hotel** (`https://api-integration-hotel.kiotviet.vn` — Header `PublicApiKey`)

## Tính năng chính
- Đầy đủ **14 nhóm / 84 endpoints** theo bộ tài liệu KiotViet Retail Public API.
- **Tự động lấy & quản lý Access Token** (`OAuth2 client_credentials`), lưu credentials tạm trên trình duyệt người dùng (`localStorage`), không lưu key gian hàng lên server.
- **Backend Proxy (`/api/token`, `/api/proxy`)** bằng FastAPI giúp vượt qua CORS và giới hạn chỉ gọi tới `id.kiotviet.vn` & `public.kiotapi.com`.
- **Chế độ an toàn (`Chỉ xem GET Only`)**: bật mặc định để tránh bấm nhầm `POST`/`PUT`/`DELETE` vào dữ liệu thật; có hộp thoại xác nhận khi gửi request ghi/xóa.
- Tự động tách **Path Params** (`{id}`, `{code}`), **Query Params**, **Headers**, **JSON Body** + nút **Copy cURL**, **Copy JSON**, **Gợi ý lỗi KiotViet tiếng Việt**, và **Lịch sử request**.
- Hỗ trợ tùy chọn mật khẩu nội bộ qua biến môi trường `APP_PASSWORD`.

## Deploy lên Vercel
1. Đẩy repo lên GitHub.
2. Vào [vercel.com](https://vercel.com) -> **Add New... -> Project** -> chọn repo này -> bấm **Deploy**.
3. *(Tùy chọn bảo mật)*: Vào **Project Settings -> Environment Variables**, thêm biến `APP_PASSWORD` để yêu cầu nhân sự nhập mật khẩu khi mở web, sau đó **Redeploy**.

## Chạy thử trên máy (Local)
```bash
pip install -r requirements.txt
uvicorn api.index:app --reload --port 8000
```
Mở `http://127.0.0.1:8000`.
