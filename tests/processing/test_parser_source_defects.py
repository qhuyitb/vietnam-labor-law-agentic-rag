"""Test parser trên các lỗi của nguồn gặp khi chạy thật (docs/notes/parser-issues.md P1–P7).

Mỗi đoạn HTML dựng lại đúng hình dạng của văn bản thật ghi trong tên test.
"""

from __future__ import annotations

from lawrag.processing.chunker import chunk_document
from lawrag.processing.parser import parse_document


def html_doc(body: str, doc_id: str = "1") -> dict:
    return {"id": doc_id, "documentContent": {"content": f"<html><body>{body}</body></html>"}}


def numbers(body: str) -> list[str | None]:
    return [a.number for a in parse_document(html_doc(body)).articles]


# --- P1: tiêu đề trong thẻ h1–h6 (NĐ 33/2016) ------------------------------------------------


def test_p1_headings_inside_h_tags_are_read():
    body = """
    <h2>Điều 1. Phạm vi điều chỉnh</h2><p>Nghị định này quy định chi tiết.</p>
    <h6>Mục 2</h6><h6>CHẾ ĐỘ HƯU TRÍ</h6>
    <h2><span>Điều 2. Đối tượng và điều kiện hưởng lương hưu</span></h2>
    <p>1. Người lao động quy định tại Khoản 1.</p>
    """
    parsed = parse_document(html_doc(body))
    assert [a.number for a in parsed.articles] == ["1", "2"]
    assert parsed.articles[1].section_title == "Mục 2"


# --- P2, P3, P4: tiêu đề Điều gắn nhầm class hoặc gõ sai ------------------------------------


def test_p3_article_heading_marked_as_clause_is_an_article():
    # Luật BHXH 41/2024: "Điều 6." bị gắn class prov-clause
    body = """
    <p class="prov-article">Điều 5. Nguyên tắc bảo hiểm xã hội</p>
    <p class="prov-clause">1. Mức hưởng được tính trên cơ sở mức đóng.</p>
    <p class="prov-clause">Điều 6. Chính sách của Nhà nước đối với bảo hiểm xã hội</p>
    <p class="prov-clause">1. Xây dựng hệ thống bảo hiểm xã hội đa tầng.</p>
    """
    parsed = parse_document(html_doc(body))
    assert [a.number for a in parsed.articles] == ["5", "6"]
    assert parsed.articles[1].title == "Chính sách của Nhà nước đối với bảo hiểm xã hội"
    assert len(parsed.articles[1].clauses) == 1


def test_p3_clause_that_mentions_an_article_stays_a_clause():
    body = """
    <p class="prov-article">Điều 1. Sửa đổi, bổ sung một số điều</p>
    <p class="prov-clause">Điều 3 được sửa đổi như sau:</p>
    <p class="prov-clause">Điều 7. Không liền số nên không phải tiêu đề</p>
    """
    assert numbers(body) == ["1"]


def test_p4_misspelled_article_word_is_accepted():
    body = """
    <p class="prov-article">Điều 37. Tạm dừng đóng</p>
    <p class="prov-article">Điêu 38. Chậm đóng bảo hiểm xã hội bắt buộc</p>
    """
    assert numbers(body) == ["37", "38"]


def test_p2_broken_heading_after_a_section_keeps_its_clauses():
    # NĐ 85/2026: "ề 27." gắn class prov-content, đứng ngay sau tiêu đề Mục
    body = """
    <p class="prov-article">Điều 26. Hoàn trả cho người sử dụng lao động</p>
    <p class="prov-clause">1. Nội dung khoản.</p>
    <p class="prov-section">Mục 5 CHẾ ĐỘ CÔNG BỐ THÔNG TIN</p>
    <p class="prov-content">ề 27. Tài liệu giới thiệu về quỹ bảo hiểm hưu trí bổ sun</p>
    <p class="prov-clause">1. Trước khi ký hợp đồng tham gia quỹ hưu trí.</p>
    """
    parsed = parse_document(html_doc(body))
    assert [a.number for a in parsed.articles] == ["26", "27"]
    assert parsed.articles[1].section_title == "Mục 5 CHẾ ĐỘ CÔNG BỐ THÔNG TIN"
    assert "Trước khi ký" in parsed.articles[1].text


def test_p2_clauses_without_any_heading_are_kept_and_reported():
    # NĐ 85/2026 Điều 32: nguồn không có tiêu đề nào, không đoán số
    body = """
    <p class="prov-article">Điều 31. Chế độ báo cáo</p>
    <p class="prov-chapter">Chương III DOANH NGHIỆP QUẢN LÝ QUỸ</p>
    <p class="prov-clause">1. Là doanh nghiệp thành lập hợp pháp tại Việt Nam.</p>
    <p class="prov-article">Điều 33. Hồ sơ đề nghị cấp Giấy chứng nhận</p>
    """
    parsed = parse_document(html_doc(body))
    assert [a.number for a in parsed.articles] == ["31", None, "33"]
    assert "hợp pháp" in parsed.articles[1].text
    assert any("Điều không có tiêu đề" in w for w in parsed.warnings)


# --- P5: Điều trích dẫn trong văn bản sửa đổi (NĐ 88/2015) ----------------------------------


def test_p5_quoted_articles_of_an_amending_decree_are_content():
    body = """
    <div>Điều 1. Sửa đổi, bổ sung một số điều của Nghị định số 95/2013/NĐ-CP</div>
    <div>19a. Bổ sung Điều 24b như sau:</div>
    <div>“Điều 24b. Vi phạm quy định về đóng kinh phí công đoàn</div>
    <div>Điều 24c. Vi phạm quy định về sử dụng biện pháp kinh tế</div>
    <div>1. Phạt tiền từ 5.000.000 đồng đến 10.000.000 đồng.”</div>
    <div>20. Sửa đổi, bổ sung Điều 27 như sau:</div>
    <div>“Điều 27. Vi phạm quy định về lập hồ sơ</div>
    <div>1. Phạt tiền.”</div>
    <div>Điều 2. Điều khoản thi hành</div>
    """
    parsed = parse_document(html_doc(body))
    assert [a.number for a in parsed.articles] == ["1", "2"]
    first = parsed.articles[0]
    assert [c.number for c in first.clauses] == ["19a", "20"]
    assert "Điều 24c" in first.clauses[0].text


def test_p5_ordinary_list_after_as_follows_is_still_split():
    body = """
    <div>Điều 5. Mức trợ cấp</div>
    <div>Mức trợ cấp được tính như sau:</div>
    <div>1. Trợ cấp một lần.</div>
    <div>2. Trợ cấp hằng tháng.</div>
    """
    parsed = parse_document(html_doc(body))
    assert [c.number for c in parsed.articles[0].clauses] == ["1", "2"]


# --- P6: phụ lục có số, tên viết thường (TT 21/2021) ----------------------------------------


def test_p6_numbered_appendix_with_lowercase_title_leaves_the_article():
    body = """
    <p class="prov-article">Điều 16. Tổ chức thực hiện</p>
    <p class="prov-clause">3. Trong quá trình thực hiện nếu có khó khăn thì phản ánh.</p>
    <p><strong>Phụ lục I. Các biểu mẫu về người lao động đi làm việc ở nước ngoài</strong></p>
    <p>Mẫu số 01</p>
    """
    parsed = parse_document(html_doc(body))
    assert "Mẫu số 01" not in parsed.articles[0].text
    assert [a.label for a in parsed.appendices] == ["Phụ lục I"]


def test_p6_sentence_about_an_appendix_is_not_a_heading():
    body = """
    <div>Điều 1. Ban hành danh mục</div>
    <div>Phụ lục I kèm theo Thông tư này quy định danh mục.</div>
    """
    parsed = parse_document(html_doc(body))
    assert parsed.appendices == [] and "Phụ lục I kèm theo" in parsed.articles[0].text


def test_attached_regulation_with_note_at_the_end_of_its_title():
    # QĐ 488/QĐ-BHXH: chú thích "(Ban hành kèm theo ...)" dính cuối dòng tên, 126 nghìn ký tự của
    # quy định kèm theo từng dính vào Điều 3
    body = """
    <div>Điều 1. Ban hành kèm theo Quyết định này Quy định quản lý chi trả.</div>
    <div>Điều 2. Quyết định này có hiệu lực thi hành.</div>
    <div>Điều 3. Thủ trưởng các đơn vị chịu trách nhiệm thi hành.</div>
    <div>QUY ĐỊNH</div>
    <div>VỀ QUẢN LÝ CHI TRẢ (Ban hành kèm theo Quyết định số 488/QĐ-BHXH)</div>
    <div>Điều 1. Phạm vi áp dụng</div>
    """
    parsed = parse_document(html_doc(body))
    assert [a.number for a in parsed.articles] == ["1", "2", "3"]
    assert len(parsed.articles[2].text) < 80
    assert [a.label for a in parsed.appendices] == ["Văn bản kèm theo"]


def test_attached_regulation_is_chunked_one_article_per_chunk_without_clashing_numbers():
    # QĐ 10/2024/QĐ-UBND: Quy chế kèm theo từng gộp thành một phụ lục; nay mỗi Điều một chunk, số
    # Điều nằm trong appendix_label để không lẫn với Điều 1–3 của chính Quyết định
    body = """
    <div>Điều 1. Ban hành kèm theo Quyết định này Quy chế làm việc.</div>
    <div>Điều 2. Quyết định này có hiệu lực thi hành.</div>
    <div>QUY CHẾ</div>
    <div>LÀM VIỆC (Ban hành kèm theo Quyết định số 10/2024/QĐ-UBND)</div>
    <div>Điều 1. Phạm vi điều chỉnh</div><div>Quy chế này quy định việc làm việc.</div>
    <div>Điều 2. Nguyên tắc</div><div>Làm việc theo chế độ thủ trưởng.</div>
    """
    doc = html_doc(body)
    chunks = chunk_document(parse_document(doc), doc)
    main = [c for c in chunks if c.level == "article"]
    attached = [c for c in chunks if c.level == "appendix"]
    assert [c.metadata.article_number for c in main] == ["1", "2"]
    labels = [c.metadata.appendix_label for c in attached]
    assert [lbl.split(" – ")[0] for lbl in labels if lbl.startswith("Điều")] == ["Điều 1", "Điều 2"]
    assert all(c.metadata.article_number is None for c in attached)
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert any("Làm việc theo chế độ thủ trưởng" in c.text for c in attached)


def test_oversized_amendment_is_cut_at_the_quoted_articles():
    # Luật 35/2018/QH14: một Khoản trích nguyên một chương; mảnh cắt an toàn phải theo từng Điều được trích
    quoted = "".join(
        f"<p>“Điều {n}. Tiêu đề {n}</p>" + "<p>Nội dung sửa đổi dài lặp lại.</p>" * 60
        for n in range(30, 36)
    )
    body = f"""
    <p class="prov-article">Điều 1. Sửa đổi Luật X</p>
    <p class="prov-clause">1. Chương III được sửa đổi như sau:</p>{quoted}
    """
    doc = doc_meta(body)
    pieces = [c for c in chunk_document(parse_document(doc), doc) if "~" in c.chunk_id]
    assert len(pieces) > 1 and all(len(c.text) <= 3000 for c in pieces)
    starts = [c.text.split("\n", 1)[0] for c in pieces[1:]]
    assert all(
        s.startswith("“Điều") for s in starts
    )  # mảnh sau luôn bắt đầu ở đầu một Điều được trích
    assert {c.metadata.article_number for c in pieces} == {"1"}


def test_attached_list_titled_danh_muc_becomes_an_appendix_not_part_of_the_last_article():
    # QĐ 955/1998/QĐ-BLĐTBXH: "DANH MỤC ... (Ban hành kèm theo ...)" sau Điều cuối, bảng danh mục giữ lại
    body = """
    <div>Điều 1. Ban hành danh mục trang bị.</div>
    <div>Điều 2. Quyết định này có hiệu lực.</div>
    <table><tr><td></td><td>KT. BỘ TRƯỞNG (Đã ký)</td></tr></table>
    <div>DANH MỤC</div>
    <div>TRANG BỊ BẢO VỆ CÁ NHÂN (Ban hành kèm theo Quyết định 955/1998/QĐ-BLĐTBXH)</div>
    <table><tr><td>1</td><td>Quan trắc viên</td><td>Quần áo vải</td></tr></table>
    """
    parsed = parse_document(html_doc(body))
    assert [a.number for a in parsed.articles] == ["1", "2"]
    assert "DANH MỤC" not in parsed.articles[1].text
    (attached,) = parsed.appendices
    assert "| 1 | Quan trắc viên | Quần áo vải |" in attached.text


# --- P7: văn bản cũ không có Điều -----------------------------------------------------------


def test_p7_roman_sections_become_units():
    # TT 10/2003/TT-BLĐTBXH
    body = """
    <p>THÔNG TƯ Hướng dẫn thực hiện chế độ bồi thường</p>
    <p>Căn cứ Nghị định số 110/2002/NĐ-CP;</p>
    <p>I. ĐỐI TƯỢNG VÀ PHẠM VI ÁP DỤNG</p>
    <p>Đối tượng áp dụng là người lao động làm việc theo hợp đồng.</p>
    <p>II. CHẾ ĐỘ BỒI THƯỜNG, TRỢ CẤP</p>
    <p>1. Bồi thường khi bị tai nạn lao động.</p>
    <p>a) Mức bồi thường.</p>
    <p>2. Trợ cấp.</p>
    """
    parsed = parse_document(html_doc(body))
    assert [(a.unit, a.number, a.title) for a in parsed.articles] == [
        ("section", "I", "ĐỐI TƯỢNG VÀ PHẠM VI ÁP DỤNG"),
        ("section", "II", "CHẾ ĐỘ BỒI THƯỜNG, TRỢ CẤP"),
    ]
    assert [c.number for c in parsed.articles[1].clauses] == ["1", "2"]
    assert "Căn cứ" not in parsed.articles[0].text
    assert not any("Điều" in w for w in parsed.warnings)


def test_p7_numbered_items_without_sections_form_one_body():
    # TT 74/2003/TTLT/BTC-TLĐLĐVN: mục đánh "1/", "2/"
    body = """
    <p>THÔNG TƯ LIÊN TỊCH Hướng dẫn phương thức thu, nộp kinh phí công đoàn</p>
    <p>Căn cứ vào Điều 153 Bộ Luật lao động;</p>
    <p>1/ Việc thành lập tổ chức công đoàn ở các doanh nghiệp.</p>
    <p>2/ Kinh phí công đoàn được trích nộp hằng tháng.</p>
    """
    parsed = parse_document(html_doc(body))
    assert [(a.unit, a.number) for a in parsed.articles] == [("body", None)]
    assert [c.number for c in parsed.articles[0].clauses] == ["1", "2"]


def test_p7_prose_document_is_kept_whole_but_tiny_one_is_not():
    prose = "<p>" + "Nội dung chỉ thị viết liền không đánh số. " * 10 + "</p>"
    assert [a.unit for a in parse_document(html_doc(prose)).articles] == ["body"]
    assert parse_document(html_doc("<p>không có điều nào</p>")).articles == []


# --- Chunk và trích dẫn cho đơn vị mới ------------------------------------------------------


def doc_meta(body: str) -> dict:
    return {**html_doc(body, "10"), "docNum": "10/2003/TT-BLĐTBXH", "title": "Thông tư 10/2003"}


def test_section_chunks_cite_muc_and_diem():
    body = """
    <p>I. PHẠM VI</p><p>Nội dung phạm vi.</p>
    <p>II. CHẾ ĐỘ</p><p>1. Bồi thường.</p><p>2. Trợ cấp.</p>
    """
    doc = doc_meta(body)
    chunks = chunk_document(parse_document(doc), doc, max_article_chars=20)
    assert chunks[0].citation == "Mục I Thông tư 10/2003 10/2003/TT-BLĐTBXH"
    assert chunks[0].context_string.endswith("Mục I. PHẠM VI")
    assert chunks[1].citation.startswith("Điểm 1 Mục II")
    assert chunks[1].metadata.unit == "section"


def test_oversized_chunk_is_cut_into_pieces_pointing_at_the_original():
    # TT 136/2020/TT-BQP: danh mục biểu mẫu không có tiêu đề "Phụ lục" nằm trong một khoản
    rows = "".join(["<p>Dòng danh mục biểu mẫu rất dài lặp lại nhiều lần.</p>"] * 400)
    body = f"""
    <p class="prov-article">Điều 1. Danh mục</p>
    <p class="prov-clause">1. Ngắn.</p>
    <p class="prov-clause">2. Danh mục gồm:</p>{rows}
    """
    doc = doc_meta(body)
    chunks = chunk_document(parse_document(doc), doc)
    pieces = [c for c in chunks if c.chunk_id.startswith("10:1:2~")]
    assert len(pieces) > 1 and all(len(c.text) <= 3000 for c in pieces)
    assert {c.parent_id for c in pieces} == {"10:1"}
    assert len({c.chunk_id for c in chunks}) == len(chunks)


def test_document_laid_out_inside_a_table_is_not_lost():
    # 26-LĐTT: toàn văn nằm trong một bảng, bước làm sạch bỏ bảng thì văn bản rỗng
    body = """
    <table><tr><td><p>Điều 1. Phạm vi áp dụng</p><p>1. Người lao động trong xí nghiệp.</p>
    <p>Điều 2. Hiệu lực</p><p>Thông tư này có hiệu lực từ ngày ký.</p></td></tr></table>
    """
    assert numbers(body) == ["1", "2"]


def test_a_table_cell_starting_with_dieu_never_becomes_an_article():
    # Bảng số liệu nay được giữ dưới dạng dòng `| ... |`, nên ô bắt đầu bằng "Điều 9." không thành Điều mới
    body = """
    <p>Điều 1. Mức lương</p><p>Mức lương theo bảng sau.</p>
    <table><tr><td><p>Điều 9. Dòng trong bảng</p></td><td>5.310.000</td></tr></table>
    """
    doc = parse_document(doc_meta(body))
    assert [a.number for a in doc.articles] == ["1"]
    assert "| Điều 9. Dòng trong bảng | 5.310.000 |" in doc.articles[0].text


# --- P8: khoản được trích trong văn bản sửa đổi không thành Điều giả (NĐ 148/2018) ----------


def test_p8_quoted_clause_of_an_amending_decree_is_not_a_broken_article_heading():
    body = """
    <p class="prov-article">Điều 1. Sửa đổi, bổ sung một số điều của Nghị định số 05/2015/NĐ-CP</p>
    <p class="prov-clause">1. Sửa đổi, bổ sung khoản 2 Điều 7 như sau:</p>
    <p class="prov-content">“2. Khi người sử dụng lao động sửa đổi thời hạn hợp đồng.</p>
    <p class="prov-content">2. Nội dung tiếp theo của phần được trích.”</p>
    <p class="prov-article">Điều 2. Hiệu lực thi hành</p>
    """
    parsed = parse_document(html_doc(body))
    assert [a.number for a in parsed.articles] == ["1", "2"]
    assert "Khi người sử dụng lao động" in parsed.articles[0].text
    assert "phần được trích" in parsed.articles[0].text


# --- P9: số tiền, đề mục con không thành Khoản ở đường regex (TT 06/LB-TT, 01/2001/TTLT) ------


def test_p9_amounts_at_line_start_stay_inside_the_clause():
    body = """
    <div>Điều 3. Cách tính</div>
    <div>1. Mức lương hưu được điều chỉnh như sau:</div>
    <div>305. 621 đồng x 192% = 586.792 đồng/tháng</div>
    <div>375.000 đồng x 1,167 = 437.625 đồng.</div>
    <div>2. Mức sinh hoạt phí hằng tháng.</div>
    """
    clauses = parse_document(html_doc(body)).articles[0].clauses
    assert [c.number for c in clauses] == ["1", "2"]
    assert "586.792" in clauses[0].text and "437.625" in clauses[0].text


def test_p9_numbered_subheadings_merge_into_their_clause():
    body = """
    <div>Điều 4. Tổ chức thực hiện</div>
    <div>1. Lập dự toán.</div>
    <div>2. Hoạt động:</div>
    <div>2.1. Truyền thông.</div>
    <div>2. 2. Quản lý, điều hành.</div>
    <div>3. Quyết toán.</div>
    """
    clauses = parse_document(html_doc(body)).articles[0].clauses
    assert [c.number for c in clauses] == ["1", "2", "3"]
    assert "2.1. Truyền thông" in clauses[1].text and "2. 2. Quản lý" in clauses[1].text


def test_p9_inner_list_does_not_hide_the_next_outer_item():
    # NĐ 61/2020: danh sách 1, 2 của phần trích xen giữa mục 11 và 12 của văn bản sửa đổi
    items = "".join(f"<div>{n}. Sửa đổi Điều {n + 10}.</div>" for n in range(1, 12))
    body = f"""
    <div>Điều 1. Sửa đổi, bổ sung một số điều</div>
    {items}
    <div>1. Người lao động đang đóng bảo hiểm.</div>
    <div>2. Người lao động đã nghỉ việc.</div>
    <div>12. Sửa đổi, bổ sung Điều 24.</div>
    """
    numbers_ = [c.number for c in parse_document(html_doc(body)).articles[0].clauses]
    assert numbers_[-3:] == ["1", "2", "12"]


def test_p9_a_date_does_not_open_the_body_of_an_old_circular():
    body = """
    <p>THÔNG TƯ SỬA ĐỔI THÔNG TƯ SỐ 09/2003/TT-BLĐTBXH NGÀY</p>
    <p>15/4/2003 CỦA BỘ LAO ĐỘNG - THƯƠNG BINH VÀ XÃ HỘI</p>
    <p>1/ Về chuyển xếp lương.</p>
    <p>2/ Về phụ cấp.</p>
    """
    parsed = parse_document(html_doc(body))
    assert [c.number for c in parsed.articles[0].clauses] == ["1", "2"]
    assert "15/4/2003" not in parsed.articles[0].text
