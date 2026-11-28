# Thẻ công thức (cơ sở tri thức công thức, deviation #86)

Mỗi file YAML là danh sách thẻ của một văn bản. Một thẻ là một quy tắc tính viết sẵn: các dữ kiện cần
có, các trường hợp (đoạn căn cứ `passage_id`, quote nguyên văn, điều kiện `when`, công thức). Lúc chạy
(`FORMULA_CARDS_ENABLED=true`), mô hình chỉ chọn thẻ và trích dữ kiện của câu hỏi, còn code chọn trường hợp
và tính (`src/lawrag/agent/formula_cards.py`, `calc_table.py`).

## Phạm vi

Chọn theo **kho**, không theo bộ câu hỏi (tránh thiên lệch chọn quy tắc, Witt và cộng sự 2024), hai tầng
(`src/lawrag/agent/formula_scope.py`, `make formula-scope`):

- **Tầng 1** (phải có thẻ hoặc lý do bỏ): sáu luật chuyên ngành còn hiệu lực (BLLĐ 45/2019, Luật BHXH
  41/2024, Luật Việc làm 74/2025, Luật ATVSLĐ 84/2015, Luật Công đoàn 50/2024, Luật NLĐ đi làm việc ở nước
  ngoài 69/2020) và mọi văn bản còn hiệu lực nối về chúng bằng cạnh mã 3 hoặc 9, trừ văn bản cho đối tượng
  đặc thù (quân đội, quốc phòng, công an, cán bộ, công chức, viên chức, nhà giáo).
- **Tầng 2**: phần còn lại của kho, đi bảng tự chép (#78), không có thẻ.

Trong tầng 1, Điều có dấu hiệu phép tính là ứng viên; `coverage.csv` gán nhãn từng ứng viên kèm lý do:
A quy tắc tính cụ thể, tự đủ nghĩa (phải có thẻ); B ngưỡng điều kiện; C tùy nghi, nêu nguyên tắc hoặc khớp
nhầm; D dẫn chiếu, nhắc lại Điều khác; E tỷ lệ không dùng để tính quyền lợi, nghĩa vụ (xử phạt, quỹ, kỹ
thuật, biểu quyết). Khi viết thẻ không mở câu hỏi nhóm 5 của bộ kiểm thử.

Độ phủ (28/11/2026): 265 Điều ứng viên trong 60 văn bản; nhãn A 117, B 26, C 24, D 21, E 77; **115/117 Điều A
có thẻ**. Hai Điều A chưa có thẻ là NĐ 159/2025 Điều 6, 7 (đóng một lần, chiết khấu/lãi gộp): công thức mất
trong nguồn vbpl, chưa có bản chính thức để vá.

127 thẻ trong 28 file, mỗi file một văn bản (`<số hiệu>.yaml`): nhiều nhất Luật BHXH 41/2024 (24), BLLĐ (14),
NĐ 158/2025 (12), NĐ 145/2020 (10), NĐ 159/2025 (9). `formula_cards list` in đủ danh sách.

## Cách viết một thẻ

```yaml
- id: nđ158-8-cham-dong              # duy nhất trong toàn bộ thư mục
  doc_id: '178757'
  doc_num: 158/2025/NĐ-CP
  article: '8'
  title: ...                         # mô hình đọc để chọn thẻ
  asked: ...                         # đại lượng thẻ tính ra
  unit: đồng
  facts:                             # dữ kiện; kind: number (mặc định) hoặc flag (0/1), default nếu câu hỏi không nêu
  - {name: so_tien_phai_dong, description: ...}
  cases:
  - passage_id: '178757:8'           # chunk_id trong data/processed/chunks.jsonl
    quotes: [...]                    # nguyên văn trong đoạn passage_id
    when: hoi_tong == 0              # trống = luôn áp dụng
    formula: 0.03% * so_tien_phai_dong * so_ngay_cham
  drafted_by: ...
  reviewed_by: [qhuyitb]             # người đã đối chiếu thẻ với văn bản
```

Biểu thức dùng cú pháp của tool `calculate` (+ - * / **, %, min, max, round, floor). Làm tròn lên viết
thành `-floor(-x)`.

## Kiểm

```bash
make formula-cards-check     # mọi thẻ với chunks.jsonl; in "N/N thẻ đạt", thẻ lỗi kèm lý do
.venv/bin/python -m lawrag.agent.formula_cards list   # id, văn bản, tiêu đề, người duyệt
```

Phép kiểm: quote nằm nguyên văn trong đoạn `passage_id`; tên trong `when` và công thức là dữ kiện của
thẻ; biểu thức parse được bằng bộ đánh giá AST của `calculate`; tỷ lệ và hằng số có trong quote. Chạy lại
sau mỗi lần `make process` vì chunk có thể đổi.

## Người duyệt

Thẻ do Claude soạn (`drafted_by`); `reviewed_by: [qhuyitb]` trên cả 127 thẻ theo xác nhận của người dùng ngày 28/11/2026. Phép kiểm tự động chỉ chắc quote và con số
có trong luật; việc chọn đúng trường hợp và điều kiện cần một người đọc lại. Ba thẻ NĐ 158 Điều 23, 24
dùng công thức chép từ bản PDF ký (`processing/formula_patches.py`), nguồn là bản ký trên datafiles.chinhphu.vn (vbpl trả 401 cho file gốc). Các chỗ cần người duyệt chú ý riêng (ghi trong `note` của thẻ): `tt19-7-so-nguoi-so-cuu` (cách đếm
"tăng thêm"), `nđ39-33-ho-tro-hoc-sinh-tnld` (nguồn ghi "từ 8 % trở lên", nhiều khả năng là 81%),
`bllđ-169-tuoi-nghi-huu` và `nđ135-4-tuoi-nghi-huu` (chỉ đúng từ năm 2021).

### Cách duyệt

Với mỗi thẻ: mở Điều ở `passage_id` (vbpl.vn hoặc `data/processed/chunks.jsonl`), đối chiếu `title`, `asked`,
từng trường hợp (`when` có đúng điều kiện của luật, `formula` có đúng phép tính), dữ kiện mặc định
(`default`) có đúng là điều luật mặc nhiên áp dụng khi câu hỏi không nêu. Đúng thì thêm tên người duyệt vào
`reviewed_by` của thẻ đó; sai thì ghi vào `note` và báo người soạn sửa. Chỉ ghi tên khi người đó đã đọc thẻ;
`formula_cards list` in người duyệt của từng thẻ để biết còn bao nhiêu thẻ chưa duyệt.

