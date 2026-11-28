# Thẻ công thức (cơ sở tri thức công thức, deviation #86)

Mỗi file YAML là danh sách thẻ của một văn bản. Một thẻ là một quy tắc tính viết sẵn: các dữ kiện cần
có, các trường hợp (đoạn căn cứ `passage_id`, quote nguyên văn, điều kiện `when`, công thức). Lúc chạy
(`FORMULA_CARDS_ENABLED=true`), mô hình chỉ chọn thẻ và trích dữ kiện của câu hỏi, còn code chọn trường hợp
và tính (`src/lawrag/agent/formula_cards.py`, `calc_table.py`).

## Phạm vi

Chọn theo **kho**, không theo bộ câu hỏi: quy tắc tính trong văn bản lõi còn hiệu lực và văn bản hướng
dẫn trực tiếp của chúng. Khi viết thẻ không mở câu hỏi nhóm 5 của bộ kiểm thử.

| File | Văn bản | Số thẻ |
|---|---|---|
| `45-2019-QH14.yaml` | Bộ luật Lao động | 10 |
| `145-2020-ND-CP.yaml` | NĐ 145/2020 (hướng dẫn BLLĐ về điều kiện lao động, quan hệ lao động) | 7 |
| `41-2024-QH15.yaml` | Luật Bảo hiểm xã hội 2024 | 18 |
| `158-2025-ND-CP.yaml` | NĐ 158/2025 (BHXH bắt buộc) | 6 |
| `12-2025-TT-BNV.yaml` | TT 12/2025/TT-BNV (BHXH bắt buộc) | 1 |
| `74-2025-QH15.yaml` | Luật Việc làm 2025 (bảo hiểm thất nghiệp) | 3 |
| `374-2025-ND-CP.yaml` | NĐ 374/2025 (bảo hiểm thất nghiệp) | 2 |
| `84-2015-QH13.yaml` | Luật An toàn, vệ sinh lao động | 5 |
| `28-2021-TT-BLDTBXH.yaml` | TT 28/2021 (tai nạn lao động, bệnh nghề nghiệp) | 2 |
| `58-2020-ND-CP.yaml` | NĐ 58/2020 (đóng bảo hiểm TNLĐ-BNN) | 1 |

Tổng 55 thẻ trong 10 văn bản (28/11/2026). Chưa có thẻ: NĐ 159/2025 (BHXH tự nguyện; công thức Điều 6, 7, 8
mất trong nguồn vbpl, chưa tìm được bản chính thức) và NĐ 88/2020.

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
  reviewed_by: []                    # người thứ hai đã đối chiếu với văn bản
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

Thẻ hiện do Claude soạn (`drafted_by`), `reviewed_by` trống. Phép kiểm tự động chỉ chắc quote và con số
có trong luật; việc chọn đúng trường hợp và điều kiện cần một người đọc lại. Ba thẻ NĐ 158 Điều 23, 24
dùng công thức chép từ bản PDF ký (`processing/formula_patches.py`), nguồn là bản sao trên trang bên thứ ba.
