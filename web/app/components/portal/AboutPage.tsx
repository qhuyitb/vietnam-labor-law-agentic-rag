"use client";

import Link from "next/link";

import { getPublicStats } from "@/lib/api.ts";
import { formatDate } from "@/lib/format.ts";
import { GUEST_STORAGE_NOTE, RETENTION_DAYS } from "@/lib/privacy.ts";

import { useLoad } from "../useLoad";

// Các bước hệ thống đi qua khi trả lời một câu hỏi (graph agentic trong src/lawrag/agent)
const STEPS = [
  [
    "Phân tích câu hỏi",
    "Nhận diện câu hỏi có thuộc pháp luật lao động không, tách ý, xác định thời điểm cần áp dụng luật (ví dụ hỏi về năm 2019 thì dùng văn bản còn hiệu lực năm 2019).",
  ],
  [
    "Tra cứu kho văn bản",
    "Agent tự chọn công cụ: tìm theo nội dung, theo từ khóa, mở văn bản, tra hiệu lực, tra văn bản liên quan, tra định nghĩa, tính toán.",
  ],
  [
    "Lọc hiệu lực",
    "Bỏ đoạn của văn bản đã hết hiệu lực hoặc bị thay thế tại thời điểm áp dụng, kèm cảnh báo khi cần.",
  ],
  [
    "Đánh giá ngữ cảnh",
    "Chấm xem các đoạn tìm được đã đủ trả lời chưa; thiếu thì viết lại truy vấn và tìm thêm, câu hỏi mơ hồ thì hỏi lại người dùng.",
  ],
  ["Sinh câu trả lời", "Chỉ dùng các đoạn đã tìm được; mỗi ý gắn trích dẫn Điều, Khoản cụ thể."],
  [
    "Kiểm trích dẫn và tự đánh giá",
    "Đối chiếu từng trích dẫn với nguyên văn đoạn luật, tự đánh giá câu trả lời có bám căn cứ không; không đủ căn cứ thì nói rõ thay vì đoán.",
  ],
] as const;

// Bốn loại kết quả của một câu hỏi
const OUTCOMES = [
  ["Đã trả lời", "Có căn cứ trong kho; câu trả lời kèm trích dẫn đã kiểm."],
  ["Cần thêm thông tin", "Câu hỏi thiếu dữ kiện; hệ thống hỏi lại, bạn bổ sung để hệ thống tìm tiếp."],
  ["Chưa đủ căn cứ", "Kho chưa có đoạn đủ để trả lời; hệ thống liệt kê văn bản liên quan để bạn tự tra."],
  ["Ngoài phạm vi", "Câu hỏi không thuộc pháp luật lao động; hệ thống từ chối."],
] as const;

const n = (v: number) => v.toLocaleString("vi-VN");

// Trang "Giới thiệu hệ thống": phần kỹ thuật tách khỏi trang chủ (review #133), dành cho người muốn
// biết hệ thống làm việc ra sao, cũng là trang trình bày trước hội đồng
export function AboutPage() {
  const { data: stats, error } = useLoad(0, getPublicStats);

  return (
    <div className="portal about">
      <header className="page-head">
        <h1>Giới thiệu hệ thống</h1>
        <p className="muted">
          Hệ thống hỏi đáp pháp luật lao động Việt Nam theo hướng Agentic RAG: thay vì tìm một lần rồi
          trả lời, một Agent tự lên kế hoạch tra cứu, kiểm hiệu lực, tìm thêm khi thiếu và chỉ trả lời
          khi có căn cứ. Mọi ý trong câu trả lời đều gắn Điều, Khoản để bạn kiểm chứng.
        </p>
      </header>

      <section id="how-it-works">
        <h2>Cách hệ thống trả lời</h2>
        <ol className="about-steps">
          {STEPS.map(([title, text]) => (
            <li key={title}>
              <strong>{title}</strong>
              <span className="muted">{text}</span>
            </li>
          ))}
        </ol>
        <p className="muted small">
          Trong khung hỏi đáp, mục &quot;Các bước xử lý&quot; dưới mỗi câu trả lời cho thấy từng bước
          hệ thống đã làm.
        </p>
      </section>

      <section id="outcomes">
        <h2>Bốn loại kết quả</h2>
        <div className="table-wrap">
          <table>
            <tbody>
              {OUTCOMES.map(([label, text]) => (
                <tr key={label}>
                  <th scope="row" className="nowrap">
                    {label}
                  </th>
                  <td>{text}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section id="corpus">
        <h2>Kho dữ liệu</h2>
        {error && <p className="error small">{error}</p>}
        <p>
          Dữ liệu lấy từ Cơ sở dữ liệu quốc gia về văn bản pháp luật (vbpl.vn): Bộ luật Lao động, các
          luật liên quan và văn bản hướng dẫn, kèm thông tin hiệu lực và quan hệ sửa đổi, thay thế.
          {stats && (
            <>
              {" "}
              Kho hiện có {n(stats.documents)} văn bản ({n(stats.in_force_documents)} còn hiệu lực),{" "}
              {n(stats.articles)} Điều và {n(stats.clauses)} Khoản
              {stats.snapshot_date && <>, cập nhật đến ngày {formatDate(stats.snapshot_date)}</>}.
            </>
          )}{" "}
          Văn bản ban hành sau ngày cập nhật chưa có trong kho. Tra từng văn bản ở trang{" "}
          <Link href="/documents">Tra cứu văn bản</Link>.
        </p>
      </section>

      <section id="data">
        <h2>Dữ liệu của bạn</h2>
        <p>
          Người hỏi về lao động hay kể chuyện riêng. Vì vậy đừng nhập họ tên, số giấy tờ hay tên công
          ty vào câu hỏi.
        </p>
        <div className="data-groups">
          <div className="data-group">
            <h3>Câu hỏi và câu trả lời</h3>
            <ul>
              <li>
                Câu hỏi và câu trả lời, <strong>kể cả khi không đăng nhập</strong>, được lưu để thống kê
                và cải thiện hệ thống. Chữ được giữ tối đa {RETENTION_DAYS} ngày rồi xóa; số liệu vận
                hành (kết quả, thời gian xử lý) giữ lại và không chứa nội dung câu hỏi. Quản trị viên xem
                được các câu hệ thống không trả lời được trong thời hạn này.
              </li>
            </ul>
          </div>
          <div className="data-group">
            <h3>Khi chưa đăng nhập</h3>
            <ul>
              <li>{GUEST_STORAGE_NOTE}</li>
              <li>
                Khách không có lịch sử hội thoại trong ứng dụng, nhưng câu hỏi của khách vẫn được lưu như
                trên.
              </li>
            </ul>
          </div>
          <div className="data-group">
            <h3>Khi có tài khoản</h3>
            <ul>
              <li>
                Có tài khoản thì email, tên hiển thị và lịch sử hội thoại được lưu để xem lại, giữ đến khi
                bạn xóa. Xóa một hội thoại sẽ xóa lịch sử trong tài khoản của bạn; bản ghi thống kê không
                còn gắn với tài khoản và bị xóa chữ sau tối đa {RETENTION_DAYS} ngày.
              </li>
              <li>
                Bạn xóa được tài khoản bất cứ lúc nào ở trang <Link href="/profile">Hồ sơ</Link> (cần
                nhập lại mật khẩu): tài khoản, phiên đăng nhập và mọi hội thoại bị xóa. Đánh giá và góp ý
                còn lại không gắn với bạn và không còn email.
              </li>
            </ul>
          </div>
          <div className="data-group">
            <h3>Góp ý và dịch vụ bên ngoài</h3>
            <ul>
              <li>
                Đánh giá và <Link href="/feedback">góp ý</Link> chỉ quản trị viên xem. Khách để email trong
                góp ý thì email bị xóa sau {RETENTION_DAYS} ngày.
              </li>
              <li>
                Khi người vận hành bật theo dõi kỹ thuật, câu hỏi còn được gửi tới Langfuse Cloud (dịch
                vụ có máy chủ ở nước ngoài), lưu theo thời hạn của dịch vụ đó (gói hiện dùng: 30 ngày).
              </li>
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
}
