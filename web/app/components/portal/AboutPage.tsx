"use client";

import Link from "next/link";
import { type RefObject, useEffect, useRef, useState } from "react";

import { getPublicStats } from "@/lib/api.ts";
import { formatDate } from "@/lib/format.ts";
import { GUEST_STORAGE_NOTE, RETENTION_DAYS } from "@/lib/privacy.ts";

import { useLoad } from "../useLoad";

// Các bước hệ thống đi qua khi trả lời một câu hỏi (graph agentic trong src/lawrag/agent)
// Mô tả viết ngắn (một, hai dòng) để đọc lướt; chi tiết từng bước xem ở "Các bước xử lý" trong khung hỏi đáp
const STEPS = [
  ["Phân tích câu hỏi", "Xác định câu hỏi có thuộc luật lao động không và thời điểm cần áp dụng."],
  ["Tra cứu kho văn bản", "Agent tự chọn công cụ để tìm và mở văn bản trong kho."],
  ["Lọc hiệu lực", "Bỏ văn bản đã hết hiệu lực hoặc bị thay thế."],
  ["Đánh giá ngữ cảnh", "Thiếu thì tìm thêm, câu hỏi mơ hồ thì hỏi lại bạn."],
  ["Sinh câu trả lời", "Chỉ dựa trên đoạn luật tìm được, mỗi ý kèm Điều, Khoản."],
  ["Kiểm trích dẫn", "Đối chiếu với nguyên văn; không đủ căn cứ thì nói rõ, không đoán."],
] as const;

// Bốn loại kết quả của một câu hỏi: [tone, nhãn, mô tả]. Tone quyết định màu viền trái của thẻ (cùng bộ
// màu với nhãn kết quả trong khung hỏi đáp)
const OUTCOMES = [
  ["ok", "Đã trả lời", "Có căn cứ trong kho; câu trả lời kèm trích dẫn đã kiểm."],
  ["info", "Cần thêm thông tin", "Câu hỏi thiếu dữ kiện; hệ thống hỏi lại, bạn bổ sung để hệ thống tìm tiếp."],
  ["warn", "Chưa đủ căn cứ", "Kho chưa có đoạn đủ để trả lời; hệ thống liệt kê văn bản liên quan để bạn tự tra."],
  ["bad", "Ngoài phạm vi", "Câu hỏi không thuộc pháp luật lao động; hệ thống từ chối."],
] as const;

const n = (v: number) => v.toLocaleString("vi-VN");

const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// Báo khi khối vừa cuộn tới (một lần), để dải số bắt đầu đếm lên lúc người đọc nhìn thấy
function useInView<T extends HTMLElement>(): [RefObject<T | null>, boolean] {
  const ref = useRef<T>(null);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setShown(true);
          io.disconnect();
        }
      },
      { threshold: 0.2 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return [ref, shown];
}

// Số đếm từ 0 lên giá trị thật một lần (0,9 s, chậm dần) khi khối chứa nó vừa hiện
function CountUp({ value, run }: { value: number; run: boolean }) {
  const [shown, setShown] = useState(0);
  // run chỉ thành true sau khi trang chạy ở trình duyệt, nên gọi matchMedia ở đây an toàn
  const instant = run && reducedMotion();
  useEffect(() => {
    if (!run || reducedMotion()) return;
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / 900);
      setShown(Math.round(value * (1 - (1 - p) ** 3)));
      if (p < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [run, value]);
  return <>{n(instant ? value : run ? shown : 0)}</>;
}

// Bốn con số của kho trên dải số: [khóa trong stats, nhãn]
const STAT_ITEMS = [
  ["documents", "văn bản"],
  ["in_force_documents", "còn hiệu lực"],
  ["articles", "Điều"],
  ["clauses", "Khoản"],
] as const;

// Trang "Giới thiệu hệ thống": phần kỹ thuật tách khỏi trang chủ (review #133), dành cho người muốn
// biết hệ thống làm việc ra sao, cũng là trang trình bày trước hội đồng
export function AboutPage() {
  const { data: stats, error } = useLoad(0, getPublicStats);
  const [statsRef, statsShown] = useInView<HTMLDivElement>();

  return (
    <div className="portal about page-enter">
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
        <div className="outcome-cards">
          {OUTCOMES.map(([tone, label, text]) => (
            <div key={label} className={`outcome-card tone-${tone}`}>
              <h3>{label}</h3>
              <p className="muted">{text}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="corpus">
        <h2>Kho dữ liệu</h2>
        {error && <p className="error small">{error}</p>}
        {/* Bốn con số của kho, đếm lên khi cuộn tới. Trình đọc màn hình bỏ qua dải này: câu mô tả bên dưới
            đã ghi đủ số, đọc số đang chạy chỉ gây nhiễu */}
        <div className="about-stats" ref={statsRef} aria-hidden="true">
          {STAT_ITEMS.map(([key, label]) => (
            <div key={key}>
              <strong>{stats ? <CountUp value={stats[key]} run={statsShown} /> : "–"}</strong>
              <span>{label}</span>
            </div>
          ))}
        </div>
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
        <p className="about-quote">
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
                Email chỉ dùng để đăng nhập và nhận mail của hệ thống: link xác minh khi đăng ký, link
                đặt lại mật khẩu khi bạn yêu cầu, và mail xác nhận đã nhận góp ý. Không gửi quảng cáo.
              </li>
              <li>
                Bạn xóa được tài khoản bất cứ lúc nào ở trang <Link href="/profile">Thông tin cá nhân</Link> (cần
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
                góp ý thì email bị xóa sau {RETENTION_DAYS} ngày; hệ thống không gửi mail tới email khách
                tự điền vì địa chỉ đó chưa được xác minh.
              </li>
              <li>
                Mail của hệ thống gửi qua máy chủ mail mà người vận hành cấu hình (khi chạy thử là Gmail),
                nên nhà cung cấp đó thấy địa chỉ người nhận và nội dung mail.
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
