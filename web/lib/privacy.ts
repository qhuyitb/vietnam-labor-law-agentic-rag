// Câu chữ về dữ liệu cá nhân, một nguồn cho trang Giới thiệu, form đăng ký, ô hỏi và thanh bên.
// Phải khớp mục "Dữ liệu cá nhân" của src/lawrag/api/README.md (review #129, #133): sửa hành vi ở
// backend thì sửa ở đây. `RETENTION_DAYS` là giá trị mặc định của `RETENTION_DAYS` ở backend.

export const RETENTION_DAYS = 90;

// Ô hỏi: nhắc người dùng đừng nhập thông tin định danh
export const COMPOSER_PRIVACY =
  "Không nhập họ tên, số giấy tờ hay tên công ty; câu hỏi được lưu để thống kê.";

// Khách không có lịch sử trong ứng dụng, nhưng câu hỏi vẫn được lưu ở nhật ký vận hành
export const GUEST_NOTE = "Bạn đang dùng với tư cách khách, không có lịch sử hội thoại.";

// Form đăng ký, đặt phía trên nút "Đăng ký"
export const REGISTER_NOTICE =
  `Khi đăng ký, hệ thống lưu email, tên hiển thị và lịch sử hội thoại của bạn để bạn xem lại. ` +
  `Câu hỏi và câu trả lời cũng được lưu để thống kê và cải thiện hệ thống; chữ được giữ tối đa ` +
  `${RETENTION_DAYS} ngày rồi xóa. Bạn xóa được hội thoại hoặc cả tài khoản bất cứ lúc nào ở trang Hồ sơ.`;

export const CONSENT_LABEL = "Tôi đã đọc và đồng ý";
