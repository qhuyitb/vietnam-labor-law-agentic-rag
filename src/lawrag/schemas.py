"""Schema của chunk và metadata đi kèm, dùng chung cho chunker, indexer và các tool.

Chunk được ghi ra data/processed/chunks.jsonl, mỗi dòng một chunk. Đây là ranh giới giữa bước
xử lý offline và bước đánh chỉ mục: đổi cách chunk thì chạy lại từ data/raw, không crawl lại.

Hai điều quan trọng về nội dung chunk:
- `text` là nguyên văn điều khoản, dùng để hiển thị và để kiểm tra trích dẫn.
- `embedding_text` là thứ thật sự đem đi embedding: chuỗi ngữ cảnh (Tên văn bản > Chương > Mục >
  tên Điều) nối với nguyên văn. Tách hai trường để không bao giờ trích dẫn nhầm phần ngữ cảnh
  do mình thêm vào thành nội dung điều luật.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ChunkLevel = Literal["article", "clause", "appendix"]
# Loại đơn vị mà chunk level "article" đại diện: Điều, hoặc với văn bản cũ không có Điều thì mục
# La Mã ("Mục II") hay cả phần thân. Đơn vị con của mục La Mã gọi là "điểm", không phải "khoản".
UnitKind = Literal["article", "section", "body"]


class ChunkMetadata(BaseModel):
    """Metadata đi kèm mỗi chunk, chính là payload lưu trong Qdrant để lọc trước khi rerank."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    doc_num: str | None = None
    doc_title: str
    doc_type: str | None = None
    agency_name: str | None = None

    issue_date: date | None = None
    eff_from: date | None = None
    eff_to: date | None = None
    # Ngày hết hiệu lực suy từ văn bản thay trực tiếp khi nguồn để trống `eff_to` (văn bản đã bị
    # thay hoặc nguồn ghi hết hiệu lực), và doc_id văn bản đó. Lọc theo thời điểm dùng
    # `eff_to or eff_to_inferred`; `eff_to` luôn là ngày của nguồn. Xem processing/validity.py.
    eff_to_inferred: date | None = None
    eff_to_inferred_by: str | None = None

    # Hiệu lực cấp văn bản và cấp Điều; cấp Điều để None nghĩa là theo cấp văn bản
    eff_status_code: str | None = None
    eff_effect: str | None = None
    article_eff_effect: str | None = None
    # Khoản đã hết hiệu lực nằm trong chunk cả Điều (Điều ngắn, không tách xuống Khoản). Chunk vẫn
    # được giữ vì các Khoản khác còn sống; node filter_validity và generate dùng danh sách này để
    # cảnh báo, không trích Khoản đã chết.
    expired_clauses: list[str] = Field(default_factory=list)
    repealed_by_doc_id: str | None = None
    # Cả văn bản đã bị văn bản này thay thế (cạnh mã 12 kiểm được, xem processing/validity.py).
    # Bộ lọc mặc định loại chunk có trường này; eff_status_code và eff_effect vẫn giữ đúng nguồn.
    superseded_by_doc_id: str | None = None
    validity_conflict: bool = False
    # Cảnh báo hiệu lực không đủ chắc để loại chunk (văn bản cùng tên ban hành sau; hướng dẫn văn
    # bản nay đã hết hiệu lực), filter_validity đưa vào ghi chú cho prompt. Xem processing/validity.py.
    validity_hint: str | None = None

    # Vị trí trong văn bản, phục vụ trích dẫn và tool get_document
    part_title: str | None = None
    chapter_title: str | None = None
    section_title: str | None = None
    article_number: str | None = None
    article_title: str | None = None
    clause_number: str | None = None
    unit: UnitKind = "article"
    # Nhãn phụ lục ("Phụ lục I", "Văn bản kèm theo") khi level là appendix. Phụ lục có thể là mẫu
    # biểu, không phải lúc nào cũng là căn cứ pháp lý, nên retrieval lọc được theo trường này.
    appendix_label: str | None = None

    # Tiêu đề và tóm tắt do LLM sinh, CHỈ cho những Điều mà parser báo là không có tiêu đề.
    # Dùng khi embedding và khi hiển thị gợi ý; tuyệt đối không dùng làm nội dung trích dẫn
    # (đề cương mục 3.1 và rủi ro tương ứng ở mục 4.4).
    generated_title: str | None = None
    generated_summary: str | None = None

    domain: str = "labor"
    snapshot_date: date | None = None
    source_url: str | None = None


class Chunk(BaseModel):
    """Một chunk trong kho chỉ mục. chunk_id ổn định để nạp lại là upsert, không sinh bản trùng."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    doc_id: str
    parent_id: str | None = Field(
        default=None,
        description="article_id của Điều cha khi level là clause; id phụ lục khi phụ lục bị tách",
    )
    level: ChunkLevel
    position: int = Field(default=0, description="thứ tự trong văn bản, để lấy các Điều lân cận")

    text: str = Field(description="nguyên văn điều khoản, không kèm ngữ cảnh tự thêm")
    context_string: str = Field(default="", description="Tên văn bản > Chương > Mục > tên Điều")
    metadata: ChunkMetadata

    @property
    def embedding_text(self) -> str:
        """Chuỗi thật sự đem đi embedding: ngữ cảnh, phần máy sinh (nếu có), rồi nguyên văn.

        Phần máy sinh chỉ xuất hiện ở đây, không bao giờ ở `text` hay `citation`.
        """
        parts = [self.context_string] if self.context_string else []
        meta = self.metadata
        if not meta.article_title and meta.generated_title:
            parts.append(f"[tiêu đề tạm do máy sinh] {meta.generated_title}")
        if meta.generated_summary:
            parts.append(f"[tóm tắt tạm do máy sinh] {meta.generated_summary}")
        parts.append(self.text)
        return "\n".join(parts).strip()

    @property
    def citation(self) -> str:
        """Trích dẫn ngắn gọn để hiển thị, ví dụ: Khoản 2 Điều 35 Bộ luật Lao động 45/2019/QH14."""
        meta = self.metadata
        parts: list[str] = []
        if meta.appendix_label:
            parts.append(meta.appendix_label)
        if meta.clause_number:
            parts.append(f"{'Khoản' if meta.unit == 'article' else 'Điểm'} {meta.clause_number}")
        if meta.article_number:
            parts.append(f"{'Mục' if meta.unit == 'section' else 'Điều'} {meta.article_number}")
        parts.append(meta.doc_title if not meta.doc_num else f"{meta.doc_title} {meta.doc_num}")
        return " ".join(parts)
