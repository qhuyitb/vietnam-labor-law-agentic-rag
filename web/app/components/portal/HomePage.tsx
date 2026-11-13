"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent, type KeyboardEvent } from "react";

import { getPublicStats, listPublicDocuments } from "@/lib/api.ts";
import { formatDate } from "@/lib/format.ts";
import { effectLabel, effectTone } from "@/lib/labels.ts";

import { useAuth } from "../AuthProvider";
import { useLoad } from "../useLoad";

// Chủ đề hay hỏi, mỗi chủ đề một câu hỏi mẫu: bấm là sang khung chat và hỏi luôn
const TOPICS = [
  {
    title: "Hợp đồng lao động",
    text: "Loại hợp đồng, nội dung bắt buộc, phụ lục, chấm dứt hợp đồng.",
    question: "Hợp đồng lao động phải có những nội dung chủ yếu nào?",
  },
  {
    title: "Thử việc",
    text: "Thời gian thử việc, lương thử việc, kết thúc thử việc.",
    question: "Thời gian thử việc tối đa là bao lâu và lương thử việc tối thiểu bao nhiêu?",
  },
  {
    title: "Tiền lương",
    text: "Lương tối thiểu vùng, trả lương, làm thêm giờ, làm ban đêm.",
    question: "Làm thêm giờ vào ngày nghỉ lễ được trả lương thế nào?",
  },
  {
    title: "Thời giờ làm việc, nghỉ ngơi",
    text: "Giờ làm việc, nghỉ hằng năm, nghỉ lễ tết, nghỉ việc riêng.",
    question: "Người lao động được nghỉ hằng năm bao nhiêu ngày?",
  },
  {
    title: "Kỷ luật, sa thải",
    text: "Hình thức kỷ luật, trình tự xử lý, trường hợp bị sa thải.",
    question: "Người sử dụng lao động được sa thải người lao động trong trường hợp nào?",
  },
  {
    title: "Trợ cấp, bảo hiểm",
    text: "Trợ cấp thôi việc, mất việc, bảo hiểm xã hội, thất nghiệp.",
    question: "Khi nghỉ việc, người lao động được trợ cấp thôi việc như thế nào?",
  },
];

// Các kết quả hệ thống có thể trả về cho một câu hỏi
const OUTCOMES = [
  ["Đã trả lời", "Có căn cứ trong kho; câu trả lời kèm trích dẫn đã kiểm."],
  ["Cần thêm thông tin", "Câu hỏi thiếu dữ kiện; hệ thống hỏi lại, bạn bổ sung để Agent tìm tiếp."],
  ["Chưa đủ căn cứ", "Kho chưa có đoạn đủ để trả lời; hệ thống liệt kê văn bản liên quan để bạn tự tra."],
  ["Ngoài phạm vi", "Câu hỏi không thuộc pháp luật lao động; hệ thống từ chối."],
];

// Bản xem trước câu trả lời ở hero: cho thấy chính thứ sản phẩm làm (trả lời kèm Điều, Khoản đã kiểm)
// thay cho hình minh họa. Nội dung lấy đúng khoản 2 Điều 25 Bộ luật Lao động 2019.
function AnswerPreview() {
  return (
    <div className="hero-preview" aria-label="Ví dụ một câu trả lời">
      <p className="pv-label">Ví dụ câu trả lời</p>
      <p className="pv-q">Thời gian thử việc tối đa bao lâu?</p>
      <p className="pv-a">
        Không quá 60 ngày với công việc cần trình độ cao đẳng trở lên, theo khoản 2 Điều 25
        <span className="pv-num">[1]</span> Bộ luật Lao động 2019.
      </p>
      <div className="pv-cite">
        <strong>
          <span className="pv-num">[1]</span> Khoản 2 Điều 25 Bộ luật Lao động 45/2019/QH14
        </strong>
        <span className="pv-tags">
          <span className="badge tone-ok">Còn hiệu lực</span>
          <span className="badge tone-ok">Đã kiểm trích dẫn</span>
        </span>
      </div>
    </div>
  )
}

const n = (v: number) => v.toLocaleString("vi-VN");

const askUrl = (q: string) => `/hoi-dap?q=${encodeURIComponent(q)}`;

const fetchLatest = () => listPublicDocuments({ page: 1 }, 3);

export function HomePage() {
  const router = useRouter();
  const { user } = useAuth();
  const [question, setQuestion] = useState("");
  const { data: stats } = useLoad(0, getPublicStats);
  const { data: latest, error: latestError } = useLoad(0, fetchLatest);

  function ask(e: FormEvent) {
    e.preventDefault();
    const q = question.trim();
    router.push(q ? askUrl(q) : "/hoi-dap");
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) ask(e);
  }

  return (
    <div className="home">
      <section className="home-hero">
        <div className="home-hero-inner">
          <div className="hero-copy">
          {user && <p className="hero-greeting">Xin chào, {user.display_name}</p>}
          <h1>Hỏi đáp pháp luật lao động Việt Nam, mỗi ý kèm Điều và Khoản.</h1>
          <p className="lead">
            {stats
              ? `Tra cứu ${n(stats.documents)} văn bản pháp luật lao động, bỏ qua văn bản đã hết hiệu lực và dẫn đúng Điều, Khoản để bạn tự kiểm chứng.`
              : "Tra cứu kho văn bản pháp luật lao động, bỏ qua văn bản đã hết hiệu lực và dẫn đúng Điều, Khoản để bạn tự kiểm chứng."}
          </p>
          <form className="quick-ask" onSubmit={ask}>
            <textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={onKeyDown}
              rows={1}
              maxLength={2000}
              placeholder="Nhập câu hỏi về Hợp đồng, Lương, Thử việc, Sa thải..."
              aria-label="Câu hỏi"
            />
            <button type="submit">Gửi câu hỏi</button>
          </form>
          <div className="hero-links">
            <Link href="/van-ban">Tra cứu văn bản</Link>
            <a href="#cach-hoat-dong">Hệ thống hoạt động thế nào?</a>
            {!user && <Link href="/register">Tạo tài khoản để lưu lịch sử</Link>}
          </div>
          </div>
          <AnswerPreview />
        </div>
      </section>

      <section className="stat-strip" aria-label="Kho văn bản">
        <div>
          <strong>{stats ? n(stats.documents) : "…"}</strong>
          <span>văn bản</span>
        </div>
        <div>
          <strong>{stats ? n(stats.in_force_documents) : "…"}</strong>
          <span>còn hiệu lực</span>
        </div>
        <div>
          <strong>{stats ? n(stats.articles) : "…"}</strong>
          <span>Điều</span>
        </div>
        <div>
          <strong>{stats ? n(stats.clauses) : "…"}</strong>
          <span>Khoản</span>
        </div>
        <div>
          <strong>{stats?.snapshot_date ? formatDate(stats.snapshot_date) : "…"}</strong>
          <span>dữ liệu cập nhật đến</span>
        </div>
      </section>

      <div className="home-body">
        <section>
          <div className="section-head">
            <h2>Chủ đề thường gặp</h2>
            <Link href="/hoi-dap" className="small">
              Mở khung hỏi đáp →
            </Link>
          </div>
          <div className="topic-grid">
            {TOPICS.map((t) => (
              <Link key={t.title} href={askUrl(t.question)} className="topic-card">
                <strong>{t.title}</strong>
                <span className="muted small">{t.text}</span>
                <span className="topic-q">“{t.question}”</span>
              </Link>
            ))}
          </div>
        </section>

        <div className="home-columns">
          <section className="card">
            <div className="section-head">
              <h2>Văn bản mới ban hành trong kho</h2>
              <Link href="/van-ban" className="small">
                Xem mọi văn bản →
              </Link>
            </div>
            {latestError && <p className="error small">{latestError}</p>}
            <ul className="latest-list">
              {latest?.items.map((d) => (
                <li key={d.doc_id}>
                  <Link href={`/van-ban/${encodeURIComponent(d.doc_id)}`}>{d.title}</Link>
                  <div className="doc-meta">
                    {d.doc_num && <span>{d.doc_num}</span>}
                    {d.issue_date && <span>{formatDate(d.issue_date)}</span>}
                    <span className={`badge tone-${effectTone(d.eff_effect)}`}>
                      {effectLabel(d.eff_effect)}
                    </span>
                  </div>
                </li>
              ))}
              {!latest && !latestError && <li className="muted small">Đang tải…</li>}
            </ul>
          </section>

          <section className="card" id="cach-hoat-dong">
            <h2>Cách hệ thống trả lời</h2>
            <ol className="mini-flow">
              <li>Phân tích câu hỏi và mốc thời gian áp dụng</li>
              <li>Agent tự chọn công cụ tra cứu kho văn bản</li>
              <li>Lọc bỏ văn bản hết hiệu lực, bị thay thế</li>
              <li>Đánh giá ngữ cảnh, thiếu thì tìm thêm hoặc hỏi lại</li>
              <li>Sinh câu trả lời, mỗi ý gắn trích dẫn Điều, Khoản</li>
              <li>Kiểm từng trích dẫn với đoạn luật gốc</li>
            </ol>
            <p className="muted small">
              Trong khung hỏi đáp, mục &quot;Các bước xử lý&quot; dưới mỗi câu trả lời cho thấy từng
              bước Agent đã làm.
            </p>
          </section>
        </div>

        <section id="ket-qua">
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

        <div className="home-columns">
          <section className="card" id="gioi-han">
            <h2>Phạm vi và giới hạn</h2>
            <ul>
              <li>Chỉ trả lời câu hỏi về pháp luật lao động; câu hỏi lĩnh vực khác bị từ chối.</li>
              <li>
                Dữ liệu lấy từ vbpl.vn, đến ngày cập nhật ghi ở trên; văn bản ban hành sau ngày đó
                chưa có trong kho.
              </li>
              <li>
                Câu trả lời tóm tắt từ các văn bản trong kho, có thể sai hoặc thiếu, và{" "}
                <strong>không thay thế tư vấn pháp lý của luật sư</strong>.
              </li>
              <li>Không đủ căn cứ trong kho thì hệ thống nói rõ thay vì đoán.</li>
              <li>Luôn mở thẻ trích dẫn để đọc đoạn luật gốc trước khi áp dụng.</li>
            </ul>
          </section>

          <section className="card" id="du-lieu">
            <h2>Dữ liệu của bạn</h2>
            <ul>
              <li>Khách hỏi không cần tài khoản; hội thoại không được lưu.</li>
              <li>Có tài khoản thì lịch sử hội thoại được lưu để xem lại; bạn xóa được bất cứ lúc nào.</li>
              <li>
                Câu hỏi được ghi vào nhật ký vận hành để thống kê và cải thiện hệ thống, kể cả sau khi
                xóa hội thoại, nhưng không còn gắn với tài khoản.
              </li>
              <li>
                Đánh giá và <Link href="/gop-y">góp ý</Link> của bạn chỉ quản trị viên xem. Thấy câu
                trả lời chưa đúng, hãy bấm nút &ldquo;Chưa tốt&rdquo; dưới câu trả lời.
              </li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
