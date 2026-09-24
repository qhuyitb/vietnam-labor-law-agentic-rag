"""Định nghĩa lĩnh vực của kho: văn bản nào là "pháp luật lao động trung ương".

Dùng chung cho hai nơi phải quyết cùng một câu hỏi: `vbpl/discover.py` (có tải văn bản hàng xóm
này về không, chỉ dựa vào tiêu đề trong diagram) và `processing/scope.py` (văn bản đã tải có vào
kho không). Đặt ở tầng gốc như `schemas.py` để `vbpl` không phải import ngược vào `processing`.

`is_law_title` nhận ra Luật/Bộ luật từ tiêu đề trong diagram, khi chưa tải payload (chưa có
`docType`): discover cần biết văn bản chủ là luật để xét quan hệ "căn cứ ban hành".

Từ khóa cố ý không có "giáo dục nghề nghiệp", "dạy nghề", "bảo hiểm y tế": các nhóm này ở ranh
giới, muốn lấy văn bản nào thì thêm id vào data/testset/document_list.csv.
"""

from __future__ import annotations

import re
import unicodedata

LABOR_TITLE_RE = re.compile(
    r"lao động|tiền lương|mức lương|lương hưu|lương tối thiểu|bảo hiểm xã hội|bảo hiểm thất nghiệp"
    r"|việc làm|công đoàn|an toàn, vệ sinh lao động|tai nạn lao động|bệnh nghề nghiệp|hưu trí"
    r"|đình công|thanh tra lao động|kỹ năng nghề"
    # Chủ đề của Bộ luật Lao động mà tiêu đề thường không có chữ "lao động" (NĐ 135/2020 "Quy định
    # về tuổi nghỉ hưu", QĐ 188/1999 "tuần làm việc 40 giờ", TT 36/2012 "nặng nhọc, độc hại").
    r"|nghỉ hưu|thời giờ làm việc|thời giờ nghỉ ngơi|tuần làm việc|nặng nhọc, độc hại"
    r"|phương tiện bảo vệ cá nhân",
    re.IGNORECASE,
)

# Tên cơ quan chứa chữ "lao động" nhưng không nói gì về nội dung văn bản: văn bản của Bộ về người
# có công, trẻ em, bảo trợ xã hội cũng mang tên Bộ. Bỏ cụm này trước khi dò từ khóa.
# Nguồn viết tên Bộ nhiều kiểu: "Lao động - Thương binh", "Lao động-Thương binh", "Lao động,
# Thương binh", "Lao động Thương binh".
MINISTRY_NAME_RE = re.compile(
    r"(Bộ|Sở|Phòng)?\s*Lao động\s*[-–,]?\s*Thương binh và Xã hội", re.IGNORECASE
)

# Cụm chứa từ khóa nhưng không thuộc pháp luật lao động, bỏ trước khi dò như tên Bộ:
# "vị trí việc làm" là biên chế công chức, viên chức (NĐ 36/2013 "Về vị trí việc làm và cơ cấu ngạch
# công chức"); "lao động công ích" là nghĩa vụ công dân; huân chương, danh hiệu là thi đua khen
# thưởng. Chỉ bỏ cụm, không loại cả văn bản: tiêu đề còn từ khóa khác thì vẫn khớp.
INCIDENTAL_RE = re.compile(
    r"vị trí việc làm|lao động công ích|Huân chương Lao động|Anh hùng Lao động", re.IGNORECASE
)

# "HĐND Tỉnh Hà Tĩnh", "CT UBND Tỉnh Đồng Tháp", "Hội đồng nhân dân tỉnh", "05/2024/NQ-HĐND", "308/QĐ-UB".
# Không khớp "Uỷ ban Thường vụ Quốc hội" hay "Viện kiểm sát nhân dân tối cao" (cơ quan trung ương).
LOCAL_RE = re.compile(
    r"\b(HĐND|UBND|Hội đồng nhân dân|(Ủy|Uỷ) ban nhân dân)\b"
    # ký hiệu đời cũ của UBND: "308/QĐ-UB", "05/1998/CT-UB"
    r"|/[A-ZĐ]+-UB\b",
    re.IGNORECASE,
)


# "Luật Bảo hiểm xã hội", "Bộ luật Lao động", "Luật sửa đổi, bổ sung...", hoặc số hiệu đuôi /QH.
LAW_TITLE_RE = re.compile(r"^\s*(Bộ\s+luật|Luật)\b|/QH\d", re.IGNORECASE)


# Tên các luật của lĩnh vực. Văn bản nhắc tên một trong các luật này trong tiêu đề ("Nghị định quy
# định chi tiết một số điều của Bộ luật Lao động về thời giờ làm việc") là văn bản lõi của lĩnh vực.
LABOR_LAW_NAME_RE = re.compile(
    r"Bộ\s+luật\s+Lao\s+động|Luật\s+Bảo\s+hiểm\s+xã\s+hội|Luật\s+Việc\s+làm"
    r"|Luật\s+An\s+toàn,?\s+vệ\s+sinh\s+lao\s+động|Luật\s+Công\s+đoàn"
    r"|Luật\s+Người\s+lao\s+động\s+Việt\s+Nam\s+đi\s+làm\s+việc",
    re.IGNORECASE,
)


def _nfc(text: str | None) -> str:
    """Chuẩn hóa NFC. Tên văn bản trong diagram có khi viết dấu dạng tổ hợp (NFD, "i" + dấu huyền
    rời), nhìn giống hệt nhưng regex "lao động" không khớp: 15 văn bản từng bị discover bỏ sót vì
    vậy, trong đó có TT 122/2020/TT-BCA về chế độ bảo hiểm xã hội trong Công an nhân dân."""
    return unicodedata.normalize("NFC", text or "")


def names_labor_law(title: str | None) -> bool:
    """Tiêu đề là, hoặc nhắc tới, một luật của lĩnh vực lao động."""
    return bool(LABOR_LAW_NAME_RE.search(_nfc(title)))


def is_law_title(*texts: str | None) -> bool:
    """Tiêu đề hoặc số hiệu cho thấy văn bản là Luật/Bộ luật của Quốc hội."""
    return any(LAW_TITLE_RE.search(_nfc(t)) for t in texts)


def is_labor_title(title: str | None) -> bool:
    """Tiêu đề có từ khóa của lĩnh vực lao động."""
    text = INCIDENTAL_RE.sub(" ", MINISTRY_NAME_RE.sub(" ", _nfc(title)))
    return bool(LABOR_TITLE_RE.search(text))


def is_local_text(*texts: str | None) -> bool:
    """Một trong các chuỗi (cơ quan ban hành, số hiệu, tiêu đề) cho thấy văn bản của địa phương."""
    return any(LOCAL_RE.search(_nfc(t)) for t in texts)
