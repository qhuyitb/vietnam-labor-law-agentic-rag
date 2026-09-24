"""Định nghĩa lĩnh vực của kho: văn bản nào là "pháp luật lao động trung ương".

Dùng chung cho hai nơi phải quyết cùng một câu hỏi: `vbpl/discover.py` (có tải văn bản hàng xóm
này về không, chỉ dựa vào tiêu đề trong diagram) và `processing/scope.py` (văn bản đã tải có vào
kho không). Đặt ở tầng gốc như `schemas.py` để `vbpl` không phải import ngược vào `processing`.

Từ khóa cố ý không có "giáo dục nghề nghiệp", "dạy nghề", "bảo hiểm y tế": các nhóm này ở ranh
giới, muốn lấy văn bản nào thì thêm id vào data/testset/document_list.csv.
"""

from __future__ import annotations

import re

LABOR_TITLE_RE = re.compile(
    r"lao động|tiền lương|mức lương|lương hưu|lương tối thiểu|bảo hiểm xã hội|bảo hiểm thất nghiệp"
    r"|việc làm|công đoàn|an toàn, vệ sinh lao động|tai nạn lao động|bệnh nghề nghiệp|hưu trí"
    r"|đình công|thanh tra lao động|kỹ năng nghề",
    re.IGNORECASE,
)

# Tên cơ quan chứa chữ "lao động" nhưng không nói gì về nội dung văn bản: văn bản của Bộ về người
# có công, trẻ em, bảo trợ xã hội cũng mang tên Bộ. Bỏ cụm này trước khi dò từ khóa.
MINISTRY_NAME_RE = re.compile(
    r"(Bộ|Sở|Phòng)?\s*Lao động\s*[-–]\s*Thương binh và Xã hội", re.IGNORECASE
)

# "HĐND Tỉnh Hà Tĩnh", "CT UBND Tỉnh Đồng Tháp", "Hội đồng nhân dân tỉnh", "05/2024/NQ-HĐND", "308/QĐ-UB".
# Không khớp "Uỷ ban Thường vụ Quốc hội" hay "Viện kiểm sát nhân dân tối cao" (cơ quan trung ương).
LOCAL_RE = re.compile(
    r"\b(HĐND|UBND|Hội đồng nhân dân|(Ủy|Uỷ) ban nhân dân)\b"
    # ký hiệu đời cũ của UBND: "308/QĐ-UB", "05/1998/CT-UB"
    r"|/[A-ZĐ]+-UB\b",
    re.IGNORECASE,
)


def is_labor_title(title: str | None) -> bool:
    """Tiêu đề có từ khóa của lĩnh vực lao động."""
    return bool(LABOR_TITLE_RE.search(MINISTRY_NAME_RE.sub(" ", title or "")))


def is_local_text(*texts: str | None) -> bool:
    """Một trong các chuỗi (cơ quan ban hành, số hiệu, tiêu đề) cho thấy văn bản của địa phương."""
    return any(LOCAL_RE.search(t or "") for t in texts)
