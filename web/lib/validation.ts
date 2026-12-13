// Kiểm tra form tài khoản ngay trên trình duyệt để báo lỗi dưới từng ô trước khi gửi. Backend vẫn kiểm
// lại (src/lawrag/api/auth.py); quy tắc ở đây phải khớp ở đó.

export const MIN_PASSWORD = 8;

// Cùng dạng với `_EMAIL` của backend: phần trước @ gồm chữ, số và . _ % + - (không mở đầu, kết thúc
// bằng dấu chấm, không hai chấm liền); tên miền là các nhãn chữ số, gạch ngang; đuôi 2–24 chữ cái
const EMAIL =
  /^(?!\.)(?!.*\.\.)[A-Za-z0-9._%+-]{1,64}(?<!\.)@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}$/;

// Tên miền gõ nhầm, đúng dạng nhưng không nhận được mail (gmail.co, gmail.xom, gmial.com, yahoo.con);
// khớp với `_TYPO_DOMAIN` của backend, giải thích từng nhánh ở đó
const TYPO_DOMAIN =
  /@(?:gmail\.(?!com$).+|(?:gmai|gmial|gmal|gmil|gmali|gmaill|gamil|gnail)\..+|(?:yahoo|outlook|hotmail|icloud)\.(?:co|cm|om)|.+\.(?:xom|con|vom|cpm|ocm|cmo|comm|coom))$/;

export const EMAIL_FORMAT_ERROR = "Email không đúng định dạng.";

// Email dùng để đăng ký hoặc nhận link: đúng dạng backend nhận
export function isEmail(value: string): boolean {
  const email = value.trim().toLowerCase();
  return EMAIL.test(email) && !TYPO_DOMAIN.test(email);
}

// Lỗi của ô mật khẩu mới, null là hợp lệ. `current`: mật khẩu hiện tại (form đổi mật khẩu)
export function newPasswordError(value: string, current?: string): string | null {
  if (!value.trim()) return value ? "Mật khẩu không được chỉ gồm khoảng trắng." : null;
  if (value.length < MIN_PASSWORD) return `Mật khẩu phải có ít nhất ${MIN_PASSWORD} ký tự.`;
  if (current && value === current) return "Mật khẩu mới phải khác mật khẩu hiện tại.";
  return null;
}

// Lỗi của ô nhập lại mật khẩu; chưa gõ gì thì chưa báo
export function confirmError(password: string, confirm: string): string | null {
  if (!confirm) return null;
  return confirm === password ? null : "Hai lần nhập mật khẩu chưa khớp.";
}

// Mật khẩu mới và ô nhập lại đều hợp lệ (nút gửi chỉ sáng khi đúng)
export function passwordPairOk(password: string, confirm: string, current?: string): boolean {
  return (
    Boolean(password) &&
    newPasswordError(password, current) === null &&
    confirm === password
  );
}
