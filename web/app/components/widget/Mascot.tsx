// Mascot của trợ lý (#160): con robot. Đầu navy, mặt màn hình màu giấy, ăng-ten, tai và miệng vàng đồng
// (cùng tông "dấu son" của khu quản trị). Màu lấy từ biến CSS --mascot-* trong widget.module.css để đổi
// theo sáng/tối.
export function Mascot({ size = 36 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      aria-hidden="true"
      focusable="false"
      style={{ display: "block" }}
    >
      {/* ăng-ten */}
      <path d="M20 9V5.5" stroke="var(--mascot-ink)" strokeWidth="2" strokeLinecap="round" />
      <circle cx="20" cy="4.5" r="2.4" fill="var(--mascot-gold)" />
      {/* tai */}
      <rect x="3.5" y="17" width="4" height="9" rx="2" fill="var(--mascot-gold)" />
      <rect x="32.5" y="17" width="4" height="9" rx="2" fill="var(--mascot-gold)" />
      {/* đầu */}
      <rect x="6.5" y="9" width="27" height="24" rx="7" fill="var(--mascot-ink)" />
      {/* mặt (màn hình) */}
      <rect x="10" y="13" width="20" height="15" rx="5" fill="var(--mascot-paper)" />
      {/* mắt */}
      <g className="mascot-eyes">
        <circle cx="15.5" cy="19.5" r="2.4" fill="var(--mascot-ink)" />
        <circle cx="24.5" cy="19.5" r="2.4" fill="var(--mascot-ink)" />
        <circle cx="16.3" cy="18.7" r="0.8" fill="#ffffff" />
        <circle cx="25.3" cy="18.7" r="0.8" fill="#ffffff" />
      </g>
      {/* miệng */}
      <path
        d="M16.5 24c1.9 1.5 5.1 1.5 7 0"
        fill="none"
        stroke="var(--mascot-gold)"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}
