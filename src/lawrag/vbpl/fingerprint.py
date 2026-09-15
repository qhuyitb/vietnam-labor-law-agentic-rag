"""Vân tay của một payload văn bản: dùng để phân biệt đổi thật với đổi vặt.

Gateway trả về nhiều trường biến động liên tục mà nội dung điều luật không hề đổi: `viewCount`
tăng mỗi lần có người mở trang, `updatedDate`/`updatedBy` đổi khi biên tập viên chạm vào bản ghi,
`aiResults` đổi khi hệ thống của nguồn chạy lại. So nguyên payload thì `make delta` sẽ báo "đổi"
gần như mọi văn bản mọi lần chạy, nên phải băm có chọn lọc.

Hai vân tay tách nhau vì hai loại thay đổi kéo theo hai khối lượng việc khác nhau:

- `content_hash`: toàn văn HTML đổi. Phải chạy lại cleaner, parser, chunker và embedding của
  văn bản đó.
- `meta_hash`: số hiệu, loại, cơ quan, các mốc ngày, trạng thái hiệu lực hoặc quan hệ đổi.
  Chunk giữ nguyên, chỉ phải nạp lại metadata và bảng hiệu lực.

Chuẩn hóa trước khi băm (NFC, gom khoảng trắng) để một lần biên tập chỉ thêm dấu cách hay đổi
kiểu xuống dòng không bị tính là đổi nội dung. Đây là chuẩn hóa tối thiểu, cố ý không dùng
`processing/cleaner.py`: tầng `vbpl/` không được phụ thuộc vào tầng biến đổi, và vân tay phải
giữ nguyên nghĩa kể cả khi sau này luật làm sạch đổi.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Any

from lawrag.vbpl.client import content_html

JsonDict = dict[str, Any]

_WS_RE = re.compile(r"\s+")
# Khoảng trắng giữa hai thẻ không phải nội dung: nguồn xuất lại HTML với thụt lề khác là chuyện
# thường, và đó đúng là loại "đổi vặt" mà vân tay phải bỏ qua.
_TAG_GAP_RE = re.compile(r">\s+<")

# Trường của payload /doc đổi theo lượt xem hoặc theo thao tác biên tập, không phải nội dung.
# Giữ danh sách này ở đây để lý do loại trừ nằm ngay cạnh chỗ băm.
VOLATILE_FIELDS = frozenset(
    {
        "viewCount",
        "showViewCount",
        "updatedDate",
        "updatedBy",
        "aiResults",
        "hasAIProcessed",
        "reviewStatus",
        "reviewed",
        "status",
    }
)

# Trường metadata được tính vào meta_hash. Cố định danh sách thay vì lấy "mọi trường trừ volatile"
# để một trường mới xuất hiện ở nguồn không âm thầm làm đổi vân tay của cả kho.
META_FIELDS = (
    "docNum",
    "title",
    "docType",
    "agencyName",
    "organization",
    "issueDate",
    "publicDate",
    "effFrom",
    "effTo",
    "effStatus",
    "documentFields",
    "documentMajors",
    "isConsolidatedDocument",
    "hasContent",
    "hasOriginalPdf",
    "references",
)


def normalize_text(text: str) -> str:
    """NFC, bỏ khoảng trắng giữa hai thẻ, gom mọi chuỗi khoảng trắng còn lại về một dấu cách."""
    normalized = _TAG_GAP_RE.sub("><", unicodedata.normalize("NFC", text))
    return _WS_RE.sub(" ", normalized).strip()


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def content_hash(doc: JsonDict) -> str:
    """Vân tay toàn văn. Văn bản không có nội dung vẫn có vân tay (băm của chuỗi rỗng)."""
    return _sha256(normalize_text(content_html(doc)))


def _canonical(value: Any) -> Any:
    """Bỏ trường biến động và sắp thứ tự để cùng một nội dung luôn cho cùng một chuỗi JSON."""
    if isinstance(value, dict):
        return {
            k: _canonical(v)
            for k, v in sorted(value.items())
            if k not in VOLATILE_FIELDS and v is not None
        }
    if isinstance(value, list):
        items = [_canonical(v) for v in value]
        # Nguồn không bảo đảm thứ tự của references giữa hai lần gọi, nên sắp theo dạng chuỗi.
        return sorted(items, key=lambda x: json.dumps(x, ensure_ascii=False, sort_keys=True))
    if isinstance(value, str):
        return normalize_text(value)
    return value


def meta_fingerprint(doc: JsonDict) -> JsonDict:
    """Phần metadata được tính vào vân tay, trả ra dạng đọc được để soi khi delta báo đổi."""
    return {
        field: _canonical(doc.get(field)) for field in META_FIELDS if doc.get(field) is not None
    }


def meta_hash(doc: JsonDict) -> str:
    """Vân tay metadata: đổi nghĩa là trạng thái hiệu lực, mốc ngày hoặc quan hệ đã đổi."""
    payload = json.dumps(meta_fingerprint(doc), ensure_ascii=False, sort_keys=True)
    return _sha256(payload)


# Trường của một dòng /history được tính vào vân tay. Các trường khác của nguồn (id dòng, khóa
# nội bộ) đổi mà không mang nghĩa gì với mình.
HISTORY_FIELDS = ("content", "createdDate", "createdBy", "sourceDocumentName")


def history_rows(history: JsonDict | None) -> list[JsonDict]:
    """Các dòng lịch sử hiệu lực, chỉ giữ những trường mình dùng."""
    rows = (history or {}).get("history") or []
    return [{k: row.get(k) for k in HISTORY_FIELDS} for row in rows if isinstance(row, dict)]


def history_hash(history: JsonDict | None) -> str:
    """Vân tay lịch sử hiệu lực.

    Đây là cái bẫy của delta: một văn bản tự hết hiệu lực đúng ngày `effTo` đã ghi sẵn thì nội
    dung và metadata đều không đổi, chỉ có thêm một dòng lịch sử do job của nguồn sinh ra. So
    `content_hash` hay `meta_hash` sẽ không thấy gì, nên phải có vân tay riêng cho `/history`.
    Giữ nguyên thứ tự dòng: nguồn trả mới nhất trước, thứ tự đó cũng là thông tin.
    """
    payload = json.dumps(history_rows(history), ensure_ascii=False, sort_keys=True)
    return _sha256(payload)
