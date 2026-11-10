import Link from "next/link";

// Chân trang chung cho các trang có header (trừ khung chat)
export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="site-footer-inner">
        <div>
          <strong>Hỏi đáp pháp luật lao động</strong>
          <p className="small">
            Đồ án tốt nghiệp: hệ thống Agentic RAG tra cứu pháp luật lao động Việt Nam. Dữ liệu từ Cơ
            sở dữ liệu quốc gia về văn bản pháp luật (vbpl.vn).
          </p>
        </div>
        <nav aria-label="Liên kết chân trang">
          <Link href="/hoi-dap">Hỏi đáp</Link>
          <Link href="/van-ban">Tra cứu văn bản</Link>
          <Link href="/#cach-hoat-dong">Cách hệ thống trả lời</Link>
          <Link href="/#gioi-han">Phạm vi và giới hạn</Link>
          <Link href="/#du-lieu">Dữ liệu của bạn</Link>
          <Link href="/gop-y">Góp ý</Link>
        </nav>
      </div>
      <p className="site-footer-note small">
        Câu trả lời chỉ mang tính tham khảo, không thay thế tư vấn pháp lý của luật sư.
      </p>
    </footer>
  );
}
