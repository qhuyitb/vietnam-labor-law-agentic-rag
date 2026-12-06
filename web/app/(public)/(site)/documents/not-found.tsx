import Link from "next/link";

export default function DocumentNotFound() {
  return (
    <div className="page">
      <h1>Không tìm thấy văn bản</h1>
      <p>Văn bản này không có trong kho hoặc đã được quản trị viên cho ngừng sử dụng.</p>
      <p>
        <Link href="/documents">Tra cứu văn bản</Link>
      </p>
    </div>
  );
}
