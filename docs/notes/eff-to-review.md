# Soát `eff_to` của văn bản đã chết và cạnh thay thế dùng để suy nó

Việc của TODO GĐ 4 (mục `eff_to` dưới "Các node bảo đảm độ tin cậy"), làm trước deviation #61 (lọc ngày
trong truy vấn Qdrant). Dữ liệu: `data/processed` của index v9 (2026-10-26), 2.103 văn bản có chunk,
32.729 chunk. Chỉ đọc file, không sửa dữ liệu.

## Vì sao cần

`valid_on(eff_from, eff_to, as_of)` coi `eff_to` rỗng là còn hiệu lực mãi. Văn bản đã bị thay mà nguồn
không ghi `eff_to` thì lọt mọi câu hỏi có `as_of`. `filter_validity` chỉ bỏ văn bản cũ khi văn bản
`superseded_by` của nó có trong ứng viên và đã có hiệu lực vào ngày hỏi, nhưng `superseded_by` cố ý
trỏ tới **cuối chuỗi** thay thế (`processing/validity.superseded_by`, để `get_document_status` chỉ
văn bản đang áp dụng). Ví dụ q3-12 (01/07/2022): 122/2015, 141/2017, 157/2018, 90/2019 đều trỏ tới
293/2025, chưa có hiệu lực năm 2022, nên cả bốn được giữ kèm ghi chú "không rõ ngày" và
`grade_context` chấm "mơ hồ" ở cả ba lượt đo 26/10 tối.

## Số liệu

| Nhóm văn bản đã chết, `eff_to` rỗng | Văn bản | Suy được ngày |
|---|---:|---|
| Có `superseded_by` | 124 | 116 (114 theo `eff_from` của văn bản thay **trực tiếp**, 2 có ngày ghi trong câu chữ); 8 có cạnh nhưng văn bản thay thiếu `eff_from` |
| `expired_total` theo nguồn, không có `superseded_by` | 77 | 16 có cạnh trực tiếp (chưa soát); 61 không có tín hiệu nào |
| **Tổng** | **201** (2.799 chunk) | |

Văn bản thay trực tiếp lấy từ cạnh mã 12 của nguồn (`relations.jsonl`) và câu chữ thay thế / bãi bỏ /
hết hiệu lực cả văn bản (`text_relations.jsonl`, loại `replace`, `repeal`, `expire`), chỉ tính văn bản
thay có `eff_from` sau `eff_from` của văn bản bị thay. Ở 32/116 văn bản, ngày này khác `eff_from` của
văn bản cuối chuỗi, nên không lấy ngày từ `superseded_by` được. `history` của nguồn không giúp: văn bản
bị thay chỉ có dòng `DATE_HL`, `DATE_BH`, không có ngày hết hiệu lực (141/2017).

## Soát mẫu 20 văn bản (2026-10-27)

Rút từ 116 văn bản suy được, `random.seed(20261027)`: 10 văn bản có ngày khác cuối chuỗi, 10 văn bản còn
lại. Mỗi mẫu đối chiếu câu chữ văn bản thay (câu nhắc văn bản cũ và điều hiệu lực thi hành).

| Kết quả | Số mẫu | Văn bản |
|---|---:|---|
| Đúng, câu chữ xác nhận cả văn bản và ngày | 14 | 144/2007/QĐ-TTg, 38/2016/TT-BLĐTBXH, 141/2017/NĐ-CP, 60/2008/QĐ-BLĐTBXH, 28/2020/NĐ-CP, 31/2016/TT-BLĐTBXH, 72/2000/TTLT-BTCCBCP-BTC, 26/TT-LB, 11/2013/TT-BLĐTBXH, 54/2015/TT-BLĐTBXH, 04/2015/TT-BLĐTBXH, 18/2007/QĐ-BLĐTBXH, 27/2014/TT-BLĐTBXH, 73/2014/NĐ-CP |
| Hợp lý, chỉ có cạnh mã 12, không có câu chữ để đối chiếu | 4 | 29/TT-LB, 01/2014/TT-BLĐTBXH, 5/TBXH, 166/2016/NĐ-CP |
| **Sai** | 2 | 102/NQ-CP, 111/2022/NĐ-CP |

Cả hai mẫu sai là do **cạnh đầu vào sai**, không do cách suy ngày, nên `superseded_by` hiện tại của
chúng cũng sai (đang bị loại khỏi tìm kiếm mặc định):

- **102/NQ-CP (130179), trùng số hiệu.** Văn bản trong kho là Nghị quyết ngày 03/8/2018 về chỉ tiêu
  BHXH; Điều 14 Nghị định 111/2022 cho hết hiệu lực Nghị quyết 102/NQ-CP **ngày 03/7/2020** về biên chế
  giáo dục, y tế. `text_relations` khớp theo số hiệu, bỏ qua ngày đứng ngay sau.
- **111/2022/NĐ-CP (158651), cạnh mã 12 của nguồn nhưng chỉ hết hiệu lực một phần.** Điều 16 khoản 2
  Nghị định 235/2026: "Các quy định liên quan về hợp đồng … trong đơn vị sự nghiệp công lập quy định tại
  Nghị định số 111/2022/NĐ-CP … hết hiệu lực". Phần về cơ quan hành chính vẫn còn.

## Hai kiểu lỗi cạnh trên toàn kho

**(a) Trùng số hiệu trong `text_relations`.** So năm của ngày ghi sau số hiệu trong câu với
`issue_date` của văn bản đích: 505 khớp, 20 không so được, 14 đích ngoài kho, 11 lệch. Đọc tay 11 câu
lệch: **5 trùng số hiệu thật** (102/NQ-CP, 06/LB-TT, 12/LB-TT, 58/CP, 04/2019/TT-BNV, mỗi câu có dạng
"số X ngày …" với ngày khác văn bản trong kho), 6 báo nhầm do phép kiểm thăm dò bắt ngày của văn bản
khác đứng gần hoặc nguồn gõ "nãm". Rào cần làm: chỉ so ngày đứng **ngay sau** số hiệu ("số X ngày D"),
lệch ngày ban hành thì bỏ cạnh. Riêng 04/2019/TT-BNV cần xem `issue_date` 2001-04-01 trong kho có phải
lỗi nguồn.

**(b) Cạnh mã 12 mà câu chữ không nói thay cả văn bản.** 442 cạnh mã 12 có cả hai đầu trong kho: 255 có
câu chữ xác nhận cả văn bản, 5 câu chữ chỉ nói một phần (18/2023/TT-BCT → 09/2017/TT-BCT, 67/2023/TT-BTC
→ 115/2013/TT-BTC, 74/2025/QH15 → 38/2013/QH13, 219/2025/NĐ-CP → 128/2025/NĐ-CP, 233/2025/NĐ-CP →
60/2015/QĐ-TTg), 182 câu chữ không nhắc (gồm 111/2022, câu "Các quy định liên quan … tại Nghị định số X"
không được `text_relations` bắt). Tỉ lệ sai trong 182 cạnh chưa biết: trong mẫu có 5 văn bản chỉ dựa
cạnh mã 12, 1 sai.

## Kết luận

- Suy `eff_to` theo văn bản thay trực tiếp đúng ở 18/20 mẫu; 2 mẫu sai thừa hưởng lỗi của cạnh, lỗi đó
  đã có sẵn trong `superseded_by`. Đủ tin để làm, kèm hai rào ở trên.
- Còn 85 văn bản đã chết không suy được ngày (8 + 77, trừ 16 có cạnh trực tiếp nếu soát đạt); với các văn
  bản này ghi chú "không rõ ngày" của `filter_validity` vẫn là đường cuối.
- Hiệu quả đo được trên dev nhỏ: nhóm 3 có 6 câu. Với ngày suy ra, q3-12 chỉ còn 38/2022 có hiệu lực
  vào 01/07/2022; q3-18 giữ 95/2013 (hết 15/04/2020, sau ngày hỏi 14/04/2020) và còn cần #61 để 95/2013
  vào top 10.

## Sau khi cài đặt (2026-10-27, branch `fix/derive-eff-to`, deviation #63)

Chạy `python -m lawrag.processing.pipeline --out-dir <scratchpad>` trên cùng `data/raw`, so với
`data/processed` hiện có:

- 128 văn bản có `eff_to_inferred`; trong 201 văn bản đã chết thiếu `effTo` còn 75 không có ngày.
- Văn bản bị thay thế 124 → 120. Thôi bị coi là bị thay: 102/NQ-CP và 06/LB-TT (trùng số hiệu),
  111/2022/NĐ-CP (`validity_overrides`), 09/2017/TT-BCT, 115/2013/TT-BTC, 128/2025/NĐ-CP (cạnh mã 12
  mà câu chữ chỉ nói một phần). Không văn bản nào mới bị coi là bị thay, không văn bản nào đổi đích.
- Quan hệ câu chữ 546 → 544, bỏ 6 cạnh, soát tay cả 6 đều là văn bản khác cùng số hiệu: 102/NQ-CP
  (kho 2018, câu 2020), 06/LB-TT (1994/1997), 12/LB-TT (1971/1993), 58/CP (1997/1996), 14-LĐ/TT
  (1961/1977), 12-TTLB (1993/1995). 04/2019/TT-BNV (kho ghi ban hành 2001) vẫn giữ.
- Không có ngày suy ra nào sớm hơn hoặc bằng `eff_from` của chính văn bản.
