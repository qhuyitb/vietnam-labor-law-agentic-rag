import Link from "next/link";

export interface BarItem {
  key: string;
  label: string;
  value: number;
  color: string;
  // Chú thích nhỏ cạnh nhãn, ví dụ "không cần xử lý"
  note?: string;
  href?: string;
}

// Danh sách thanh ngang: mỗi dòng một nhãn, số và thanh tỉ lệ theo dòng lớn nhất. Dòng có `href` là link.
export function BarList({ label, items }: { label: string; items: readonly BarItem[] }) {
  const max = Math.max(0, ...items.map((i) => i.value));
  return (
    <ul className="adm-barlist" aria-label={label}>
      {items.map((item) => {
        const body = (
          <>
            <span className="adm-barlist-head">
              <span>
                {item.label}
                {item.note && <span className="adm-barlist-note"> ({item.note})</span>}
              </span>
              <b>{item.value}</b>
            </span>
            <span className="adm-barlist-track" aria-hidden="true">
              <span
                className="adm-barlist-fill"
                style={{
                  width: max > 0 ? `${(item.value / max) * 100}%` : 0,
                  background: item.color,
                }}
              />
            </span>
          </>
        );
        return (
          <li key={item.key}>
            {item.href ? (
              <Link href={item.href} className="adm-barlist-row">
                {body}
              </Link>
            ) : (
              <span className="adm-barlist-row">{body}</span>
            )}
          </li>
        );
      })}
    </ul>
  );
}
