# Hướng dẫn cài đặt gửi email

Hệ thống gửi ba loại mail: link xác minh khi đăng ký, link đặt lại mật khẩu khi bấm "Quên mật khẩu?",
và mail xác nhận khi tài khoản đã xác minh gửi góp ý. Tài liệu này hướng dẫn bật phần gửi mail trên
máy của mình, từ lúc pull code tới lúc thấy mail trong hộp thư.

**Không phải cài máy chủ mail.** Có ba cách gửi: không gửi gì (in link ra terminal), dùng Mailpit
chạy trong Docker bằng một lệnh, hoặc dùng máy chủ của Gmail. Backend gửi bằng `smtplib` có sẵn
trong Python, không thêm thư viện nào.

## Bước 1. Cập nhật cơ sở dữ liệu

Chạy một lần sau khi pull code có tính năng email. Docker (`make up`) phải đang chạy.

```bash
make migrate
```

Windows không có `make` thì chạy:

```powershell
.venv\Scripts\python.exe -m alembic upgrade head
```

Lệnh này thêm hai cột vào bảng `users` (thời điểm xác minh email, khóa so trùng tên hiển thị) và tạo
bảng `email_tokens` (link một lần trong mail). Tài khoản đang có được coi là đã xác minh, nên vẫn đăng
nhập bình thường. Nếu hai tài khoản trùng tên hiển thị, lệnh dừng và báo hai tài khoản đó; đổi tên một
trong hai rồi chạy lại.

## Bước 2. Chọn cách gửi mail

Mở `.env`, copy các biến mới từ `.env.example` nếu chưa có, rồi chọn **một** trong ba cách.

| Cách | Dùng khi | Mail đi đâu |
|---|---|---|
| A. Không gửi | Chỉ muốn xem code chạy | In ra terminal backend |
| B. Mailpit | Thử các luồng trên máy mình | Hộp thư giả http://localhost:8025 |
| C. Gmail | Demo, gửi tới hộp thư thật | Hộp thư thật của người đăng ký |

### Cách A: không gửi

```
MAIL_BACKEND=log
```

Đây là giá trị mặc định. Đăng ký xong, terminal backend in dòng `mail (MAIL_BACKEND=log) tới ...`
kèm nội dung mail. Copy link trong đó dán vào trình duyệt.

### Cách B: Mailpit

Bật Mailpit:

```bash
make mail-up
```

Windows không có `make` thì chạy:

```powershell
docker compose -f docker/docker-compose.yml --profile mail up -d mailpit
```

Sửa `.env`:

```
MAIL_BACKEND=smtp
SMTP_HOST=localhost
SMTP_PORT=1025
SMTP_SECURITY=none
SMTP_USER=
SMTP_PASSWORD=
WEB_BASE_URL=http://localhost:3000
```

Mọi mail đều hiện ở http://localhost:8025, gửi tới email nào cũng được, kể cả email không có thật.
Không có mail nào ra Internet. Tắt bằng `make mail-down`.

### Cách C: Gmail

1. Dùng một Gmail riêng cho dự án. Người nhận sẽ thấy địa chỉ này là người gửi.
2. Đăng nhập Gmail đó, bật xác minh 2 bước: https://myaccount.google.com/signinoptions/twosv
3. Tạo mật khẩu ứng dụng: https://myaccount.google.com/apppasswords. Gõ tên `lawrag`, bấm **Tạo**,
   copy 16 ký tự hiện ra. Đóng khung là không xem lại được; lỡ mất thì xóa và tạo mã mới.
4. Sửa `.env`:

```
MAIL_BACKEND=smtp
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USER=<gmail dùng để gửi>
SMTP_PASSWORD=<16 ký tự, viết liền, không dấu cách>
MAIL_FROM="Hỏi đáp pháp luật lao động <gmail dùng để gửi>"
WEB_BASE_URL=http://localhost:3000
```

`SMTP_PASSWORD` là mật khẩu ứng dụng, **không phải** mật khẩu Gmail. Không gửi mã này cho ai và không
commit `.env`. Gmail cho gửi khoảng 500 mail mỗi ngày, đủ cho demo.

### `WEB_BASE_URL` phải đúng địa chỉ trang web

Link trong mail ghép từ `WEB_BASE_URL`. Sai địa chỉ thì bấm link ra trang lỗi.

- Chạy trên máy: dùng đúng cổng mà `npm run dev` báo. Nên chạy web bằng `npm run dev -- -p 3000` để
  cổng không tự đổi; cổng 3000 bị chiếm thì Next báo lỗi thay vì lặng lẽ chuyển sang 3001.
- Demo qua Cloudflare Tunnel: đặt địa chỉ tunnel (`https://....trycloudflare.com`). Link `localhost`
  chỉ mở được trên chính máy chạy server. Địa chỉ Quick Tunnel đổi mỗi lần bật tunnel, nên phải sửa lại
  dòng này và khởi động lại backend.

## Bước 3. Khởi động lại backend

Backend chỉ đọc `.env` lúc khởi động. Sửa `.env` xong thì tắt backend (Ctrl+C) và chạy lại `make api`.
Web chạy như cũ trong thư mục `web/`.

## Bước 4. Thử các luồng

| Thử | Kết quả đúng |
|---|---|
| Đăng ký tài khoản mới | Hiện màn "Kiểm tra hộp thư", nút gửi lại đếm ngược 60 giây; có mail "Xác minh email" |
| Đăng nhập khi chưa bấm link | Báo email chưa xác minh, có nút gửi lại mail |
| Bấm nút trong mail | Hiện "Kích hoạt tài khoản thành công", đã đăng nhập; bấm "Bắt đầu hỏi đáp" để vào trang hỏi đáp |
| Đăng ký lại cùng email khi chưa xác minh | Được; mail mới đến, link trong mail cũ hết dùng được |
| Đăng ký bằng tên hiển thị đã có (khác hoa thường cũng tính) | Báo tên đã có người dùng |
| "Quên mật khẩu?" ở trang đăng nhập | Có mail "Đặt lại mật khẩu"; đặt xong đăng nhập bằng mật khẩu mới |
| Đã đăng nhập, gửi một góp ý | Có mail "Đã nhận góp ý" |

## Lỗi hay gặp

| Hiện tượng | Nguyên nhân và cách sửa |
|---|---|
| Bấm link trong mail ra trang lỗi 404 hoặc trang khác | `WEB_BASE_URL` sai cổng. Sửa `.env`, khởi động lại backend, bấm gửi lại mail rồi mở **thư mới nhất** |
| Bấm link báo "link không hợp lệ" | Đang mở thư cũ. Mỗi lần gửi lại, link trong thư trước hết dùng được |
| Không thấy mail nào | Kiểm tra `MAIL_BACKEND=smtp` và đã khởi động lại backend; với Gmail thì xem cả mục Spam và tìm `in:anywhere from:<gmail gửi>` |
| Terminal backend báo `535 Username and Password not accepted` | Sai mật khẩu ứng dụng hoặc `SMTP_USER` |
| Terminal backend báo `timed out` | Mạng chặn cổng 587, thử `SMTP_PORT=465` và `SMTP_SECURITY=ssl` |
| Bấm gửi lại nhiều lần mà chỉ có một mail | Đúng thiết kế: mỗi email chỉ nhận một mail mỗi 60 giây (`EMAIL_RESEND_COOLDOWN_S`) |

## Tắt xác minh email

Đo tải hay chạy thử không cần mail thì đặt:

```
AUTH_EMAIL_VERIFICATION=false
```

Đăng ký xong đăng nhập luôn như trước khi có tính năng này. Khi chưa cấu hình mail, người quên mật
khẩu nhờ quản trị viên chạy `make reset-password EMAIL=...` trên máy chủ.

## Các biến liên quan

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `AUTH_EMAIL_VERIFICATION` | `true` | Đăng ký phải bấm link xác minh mới đăng nhập được |
| `EMAIL_VERIFY_TTL_HOURS` | `24` | Hạn link xác minh; quá hạn mà chưa xác minh thì đăng ký tạm bị xóa |
| `PASSWORD_RESET_TTL_MINUTES` | `30` | Hạn link đặt lại mật khẩu |
| `EMAIL_RESEND_COOLDOWN_S` | `60` | Giãn cách tối thiểu giữa hai mail cùng loại tới một email |
| `MAIL_BACKEND` | `log` | `log` in ra terminal, `smtp` gửi qua máy chủ SMTP |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY` | `localhost`, `1025`, `none` | Máy chủ SMTP; `SMTP_SECURITY` là `none`, `starttls` hoặc `ssl` |
| `SMTP_USER`, `SMTP_PASSWORD` | trống | Tài khoản đăng nhập SMTP (Gmail và mật khẩu ứng dụng) |
| `MAIL_FROM` | `Hỏi đáp pháp luật lao động <no-reply@lawrag.local>` | Tên và địa chỉ người gửi |
| `WEB_BASE_URL` | `http://localhost:3000` | Địa chỉ trang web mà link trong mail trỏ về |
