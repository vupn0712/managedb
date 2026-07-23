# MongoDB Local Admin

Ứng dụng web chạy local để quản lý MongoDB bằng FastAPI, PyMongo, Jinja2 và Bootstrap 5.

## Tính năng

- Kết nối MongoDB bằng connection string.
- Xem database, collection, thống kê cơ bản.
- Xem document dạng table/JSON.
- Filter JSON, sort, projection, phân trang 20/50/100.
- Thêm, sửa, xóa document với JSON editor.
- Query Playground: `find`, `count_documents`, aggregation pipeline.
- Index management: xem, tạo, xóa index; chặn xóa `_id_`.
- Import/export JSON, JSON Lines, CSV.
- Query history in-memory.
- Dark mode.
- Web login auth bằng signed HttpOnly cookie.

## Yêu cầu

- Python 3.11+
- MongoDB local hoặc MongoDB URI hợp lệ

## Cài đặt Linux/macOS

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

## Cài đặt Windows

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python run.py
```

Truy cập:

```text
http://127.0.0.1:8000
```

## Cấu hình `.env`

```env
APP_HOST=127.0.0.1
APP_PORT=8000
APP_DEBUG=true
MONGODB_QUERY_TIMEOUT_MS=10000
MAX_QUERY_LIMIT=1000
SESSION_SECRET=change-this-secret
WEB_AUTH_USERNAME=admin
WEB_AUTH_PASSWORD=change-me
WEB_AUTH_SESSION_MAX_AGE_SECONDS=43200
```

`WEB_AUTH_PASSWORD` phải được đặt trước khi dùng app. `SESSION_SECRET` nên đổi khỏi default để auth cookie còn hiệu lực sau restart.

Ví dụ MongoDB URI:

```text
mongodb://localhost:27017
mongodb://username@localhost:27017/?authSource=admin
```

## Tạo dữ liệu mẫu

```bash
python scripts/seed_sample_data.py
```

Tạo database `managedb_sample` với collections `users`, `products`, `orders`.

## Chạy test

```bash
python -m pytest
python -m pytest --cov=app
```

Kiểm tra cú pháp:

```bash
python -m compileall app scripts run.py
```

## API chính

```text
POST   /api/connections/test
POST   /api/connections/connect
GET    /api/databases
GET    /api/databases/{database}/collections
GET    /api/databases/{database}/collections/{collection}/documents
POST   /api/databases/{database}/collections/{collection}/find
POST   /api/databases/{database}/collections/{collection}/aggregate
POST   /api/databases/{database}/collections/{collection}/documents
PUT    /api/databases/{database}/collections/{collection}/documents/{document_id}
DELETE /api/databases/{database}/collections/{collection}/documents/{document_id}
GET    /api/databases/{database}/collections/{collection}/indexes
POST   /api/databases/{database}/collections/{collection}/indexes
DELETE /api/databases/{database}/collections/{collection}/indexes/{index_name}
```

Response envelope:

```json
{
  "success": true,
  "data": {}
}
```

```json
{
  "success": false,
  "error": {
    "code": "INVALID_QUERY",
    "message": "Query JSON không hợp lệ"
  }
}
```

## Bảo mật

- App mặc định chỉ bind `127.0.0.1`.
- Web UI/API yêu cầu login bằng `WEB_AUTH_USERNAME` / `WEB_AUTH_PASSWORD`.
- Auth cookie dùng `HttpOnly`, `SameSite=Lax`, signed bằng `SESSION_SECRET`.
- Không expose app ra Internet nếu chưa có reverse proxy HTTPS/rate limit phù hợp.
- Không dùng `eval`, `exec`, hoặc chạy Python code từ UI.
- Không log MongoDB URI chứa password; UI hiển thị URI đã che mật khẩu.
- Connection chỉ lưu trong memory process, không lưu password plain text xuống file.
- Query bị giới hạn bởi `MAX_QUERY_LIMIT` và timeout.
- Form thay đổi dữ liệu có CSRF token và xác nhận thao tác nguy hiểm.
