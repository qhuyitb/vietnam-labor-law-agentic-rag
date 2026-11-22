import { notFound } from "next/navigation";

// Đích của lần chuyển hướng trong `proxy.ts` khi mã văn bản không có trong kho. `notFound()` chạy
// lúc dựng trang tĩnh nên phản hồi mang mã 404; nội dung lấy từ `../not-found.tsx`.
export default function MissingDocumentPage() {
  notFound();
}
