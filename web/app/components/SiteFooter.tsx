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
          <Link href="/chat">Hỏi đáp</Link>
          <Link href="/documents">Tra cứu văn bản</Link>
          <Link href="/about">Giới thiệu hệ thống</Link>
          <Link href="/#limits">Phạm vi và giới hạn</Link>
          <Link href="/about#data">Dữ liệu của bạn</Link>
          <Link href="/feedback">Góp ý</Link>
        </nav>
      </div>
      <p className="site-footer-note small">
        Câu trả lời chỉ mang tính tham khảo, không thay thế tư vấn pháp lý của luật sư.
      </p>
    </footer>
  );
}
