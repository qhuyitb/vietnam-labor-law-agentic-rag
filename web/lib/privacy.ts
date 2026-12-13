// Câu chữ về dữ liệu cá nhân, một nguồn cho trang Giới thiệu, form đăng ký, ô hỏi và thanh bên.
// Phải khớp mục "Dữ liệu cá nhân" của src/lawrag/api/README.md (review #129, #133): sửa hành vi ở
// backend thì sửa ở đây. `RETENTION_DAYS` là giá trị mặc định của `RETENTION_DAYS` ở backend.

export const RETENTION_DAYS = 90;

// Ô hỏi: nhắc người dùng đừng nhập thông tin định danh
export const COMPOSER_PRIVACY =
  "Không nhập họ tên, số giấy tờ hay tên công ty; câu hỏi được lưu để thống kê.";

// Khách không có lịch sử trong ứng dụng, nhưng câu hỏi vẫn được lưu ở nhật ký vận hành. Hội thoại
// đang mở được giữ tạm trong sessionStorage của trình duyệt tới khi đóng tab (#160, lib/guestChat.ts)
export const GUEST_NOTE = "Hội thoại chỉ giữ đến khi bạn đóng tab. Đăng nhập để lưu lịch sử.";

// Phiên của khách không chuyển vào tài khoản khi đăng nhập sau (backend: claim_session, #160)
export const GUEST_HANDOFF_NOTE =
  "Hội thoại khi chưa đăng nhập không chuyển vào tài khoản khi bạn đăng nhập sau.";

// Hạn mức câu hỏi của khách, khớp GUEST_QUOTA_QUESTIONS mặc định ở backend (#159)
export const GUEST_QUOTA = 5;

// Trang Giới thiệu, mục "Dữ liệu của bạn": giữ tạm hội thoại khách và cookie khách
export const GUEST_STORAGE_NOTE =
  "Khi chưa đăng nhập, hội thoại đang mở được giữ tạm trong trình duyệt của bạn (sessionStorage) tới " +
  "khi đóng tab và không gửi đi đâu thêm. Trình duyệt còn giữ một cookie khách chỉ chứa mã ngẫu nhiên " +
  `để đếm số câu hỏi miễn phí (${GUEST_QUOTA} câu mỗi 24 giờ), không gắn với nội dung câu hỏi.`;

// Form đăng ký, ngay trên ô đồng ý: một câu ngắn (lưu gì, để làm gì, giữ bao lâu, xóa ở đâu).
// Bản đầy đủ (email nhận những mail nào, góp ý...) ở mục "Dữ liệu của bạn" trang Giới thiệu, form gắn
// link "Xem chi tiết" tới đó
export const REGISTER_NOTICE =
  `Lưu email, tên và lịch sử hội thoại; câu hỏi giữ tối đa ${RETENTION_DAYS} ngày để thống kê; ` +
  `xóa tài khoản ở trang Thông tin cá nhân.`;

export const CONSENT_LABEL = "Tôi đồng ý với cách lưu dữ liệu của hệ thống";
