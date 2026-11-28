import Link from "next/link";

import { SiteFeedbackForm } from "./SiteFeedbackForm";

const FAQ = [
  {
    q: "Khi nào dùng nút Hữu ích / Chưa tốt, khi nào dùng form này?",
    a: "Góp ý cho một câu trả lời cụ thể thì bấm nút Hữu ích hoặc Chưa tốt ngay dưới câu trả lời đó: quản trị viên thấy được cả câu hỏi, câu trả lời và trích dẫn bạn đã nhận. Form này dành cho góp ý chung về hệ thống.",
  },
  {
    q: "Thấy thiếu một văn bản thì báo thế nào?",
    a: "Chọn loại \"Thiếu văn bản\" và ghi số hiệu hoặc tên văn bản. Quản trị viên sẽ kiểm tra và đưa vào lần cập nhật kho tiếp theo.",
  },
  {
    q: "Tôi có nhận được phản hồi không?",
    a: "Nếu bạn đăng nhập hoặc để lại email, quản trị viên có thể liên hệ lại khi cần làm rõ. Không để email thì góp ý vẫn được ghi nhận.",
  },
  {
    q: "Góp ý của tôi được dùng làm gì?",
    a: "Chỉ quản trị viên xem, để sửa lỗi, bổ sung văn bản và cải thiện cách Agent tra cứu. Góp ý không hiển thị công khai.",
  },
];

// Trang góp ý chung: form bên trái, câu hỏi thường gặp bên phải (bấm câu hỏi để mở câu trả lời)
export function FeedbackPage() {
  return (
    <div className="portal page-enter">
      <header className="page-head">
        <h1>Góp ý</h1>
        <p className="muted">
          Báo lỗi, đề xuất tính năng hoặc cho biết văn bản còn thiếu. Quản trị viên đọc từng góp ý.
        </p>
      </header>
      <div className="split-page">
        <section className="card feedback-card">
          <h2>Gửi góp ý</h2>
          <SiteFeedbackForm />
        </section>
        <aside className="faq">
          <h2>Câu hỏi thường gặp</h2>
          {FAQ.map((f) => (
            <details key={f.q} className="faq-item">
              <summary>{f.q}</summary>
              <p>{f.a}</p>
            </details>
          ))}
          <p className="muted small">
            Muốn hỏi về pháp luật lao động? Dùng <Link href="/chat">khung hỏi đáp</Link>.
          </p>
        </aside>
      </div>
    </div>
  );
}
