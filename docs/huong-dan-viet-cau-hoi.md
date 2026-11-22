# Hướng dẫn viết bộ câu hỏi kiểm thử (đợt 1: 50 câu, đợt 2: thêm 110 câu)

> **Người viết đợt 2:** đọc mục 1–7 (quy tắc chung, vẫn giữ nguyên), rồi đọc **mục 8** (số câu, ưu
> tiên, gợi ý nguồn và cách nộp riêng cho đợt 2).

Tài liệu cho người viết câu hỏi. Bộ câu hỏi dùng để đo hệ thống có **tìm đúng điều luật** và
**trả lời đúng** không, nên mỗi câu phải có đáp án là điều khoản cụ thể nằm trong kho dữ liệu của
nhóm. Quy định gốc ở đề cương mục 3.5; tiến độ ở `TODO.md`, GĐ 2, mục "Bộ kiểm thử (đợt 1)".

Kho dữ liệu dùng để đối chiếu là **snapshot 2026-10-01**: 2.156 văn bản trung ương về lao động lấy
từ vbpl.vn giữ theo phạm vi, trong đó 2.103 văn bản có chunk để tìm kiếm (53 văn bản còn lại nguồn không
có toàn văn, xem `docs/notes/corpus-stats.md`).

**Nguyên tắc quan trọng nhất: đáp án chuẩn phải độc lập với hệ thống được đo.** Câu hỏi, điều khoản
đúng và đáp án mẫu lấy từ **văn bản luật** (vbpl.vn, vanban.chinhphu.vn), không lấy từ kết quả của
`make search` hay bất kỳ phần nào của hệ thống. Nếu dùng `make search` để chọn hoặc sửa nhãn, câu nào
hệ thống tìm trượt sẽ bị loại hay bị sửa cho khớp, bộ câu hỏi chỉ còn những câu hệ thống đã làm được,
và Recall@k đo trên bộ đó cao một cách giả tạo (rò rỉ nhãn).

---

## 1. Chuẩn bị

Người viết không cần chạy hệ thống. Đọc văn bản gốc trên vbpl.vn hoặc vanban.chinhphu.vn, chọn điều
khoản, viết câu hỏi và đáp án từ chính văn bản đó.

Kiểm một văn bản có trong kho không thì **tra chính xác theo số hiệu**, không tìm theo nội dung. Ai
đã có repo chạy tới `make process` (xem `docs/huong-dan-chay.md` mục 2.0) thì tra được ngay, không
cần mô hình:

```bash
grep -m1 -F '"doc_num":"145/2020/NĐ-CP"' data/processed/chunks.jsonl >/dev/null && echo có || echo không
```

Kiểm từng nhãn (văn bản, Điều, Khoản) có trong kho là việc của `make testset` lúc nộp (mục 7): lệnh
này đối chiếu chính xác với `data/processed/chunks.jsonl` theo số hiệu và số Điều, không dùng truy
xuất. `make search` chỉ dùng **sau khi** bộ câu hỏi đã chốt, để đo.

Điền câu hỏi vào bảng tính (Google Sheet hoặc Excel) theo đúng các cột ở `data/testset/questions_template.csv`.

---

## 2. Chia 50 câu theo 5 nhóm

| Nhóm | Nội dung | Số câu | Kiểu câu (chỉ để hình dung, không chép) |
|---|---|---|---|
| 1 | Hỏi trực tiếp, **một** điều khoản trả lời được | 15 | thời gian thử việc tối đa bao lâu (BLLĐ 45/2019/QH14 Điều 25) |
| 2 | **Nhiều bước**: cần cả luật và nghị định/thông tư hướng dẫn | 10 | làm thêm giờ ban đêm tính lương thế nào (BLLĐ Điều 98 + NĐ 145/2020/NĐ-CP Điều 57) |
| 3 | **Hiệu lực, thời điểm**: quy định nào áp dụng vào lúc nào, quy định còn hiệu lực không | 10 | lương tối thiểu vùng áp dụng năm 2020 là văn bản nào |
| 4 | **Không trả lời được từ kho**: 4 câu ngoài phạm vi lao động, 4 câu về lao động nhưng kho không có căn cứ | 8 | thủ tục sang tên sổ đỏ (ngoài phạm vi) |
| 5 | **Tính toán** theo công thức trong luật, đáp án là con số | 7 | lương X, làm thêm Y giờ ngày thường được bao nhiêu (BLLĐ Điều 98) |

Nên rải đều chủ đề: hợp đồng lao động, thử việc, tiền lương, thời giờ làm việc và nghỉ ngơi, nghỉ
phép năm, làm thêm giờ, kỷ luật và sa thải, chấm dứt hợp đồng, trợ cấp thôi việc, thai sản, bảo
hiểm xã hội, an toàn vệ sinh lao động, lao động nữ, lao động chưa thành niên, công đoàn, tranh
chấp lao động.

---

## 3. Các cột cần điền

| Cột | Bắt buộc | Cách ghi |
|---|---|---|
| `id` | có | `q<nhóm>-<số>`: `q1-01`, `q1-02`, ..., `q5-07` |
| `nhom` | có | 1 đến 5 |
| `cau_hoi` | có | câu hỏi như người lao động hoặc người làm nhân sự hỏi thật |
| `dieu_khoan_dung` | có, trừ nhóm 4 | `số hiệu Điều N` hoặc `số hiệu Điều N Khoản M`; nhiều điều khoản thì ngăn bằng `;` |
| `dap_an_mau` | có | 1–3 câu trả lời đúng theo điều khoản, viết bằng lời của mình |
| `gia_tri_so` | nhóm 5 | chỉ con số, không dấu chấm phân cách: `2307692` |
| `don_vi` | nhóm 5 | `đồng`, `ngày`, `tháng`... |
| `route_ky_vong` | có | `truy xuất` cho mọi câu, riêng câu nhóm 4 ngoài phạm vi ghi `từ chối` |
| `co_can_cu` | có | `có`; riêng câu nhóm 4 về lao động mà kho không có căn cứ ghi `không` |
| `thoi_diem` | nhóm 3 | ngày mà câu hỏi nhắc tới, dạng `2020-06-01`; câu hỏi về hiện tại thì để trống |
| `nguoi_viet` | có | tên người viết |
| `nguoi_duyet` | để trống | người khác trong nhóm điền khi duyệt (mục 6) |
| `ghi_chu` | không | điều gì người duyệt cần biết |
| `bien_the_cua` | không | để trống với câu thường; câu biến thể viết tắt ghi id câu gốc (mục 9) |

Cách ghi `dieu_khoan_dung`:

- Số hiệu ghi đúng như trên vbpl.vn: `45/2019/QH14`, `145/2020/NĐ-CP`, `10/2020/TT-BLĐTBXH`.
- Văn bản cũ không chia Điều mà chia mục La Mã thì ghi số mục vào chỗ số Điều: `21-LB/TT Điều II`.
- Ghi Khoản khi câu hỏi chỉ cần đúng một Khoản; cả Điều trả lời được thì chỉ ghi Điều.
- Nhóm 2 phải có **ít nhất hai** điều khoản, thường một của luật và một của văn bản hướng dẫn.
- Nhóm 5 ghi điều khoản **chứa công thức** (ví dụ Điều 98 cho tiền làm thêm giờ, Điều 46 cho trợ cấp
  thôi việc, Điều 113 và 114 cho số ngày phép năm).

---

## 4. Quy tắc bắt buộc

1. **Tự viết.** Không dùng ChatGPT, Gemini, Claude hay công cụ AI nào để sinh câu hỏi, đáp án hay
   điều khoản đúng. Đề cương quy định nhóm 3, 4, 5 viết tay hoàn toàn và mọi nhãn cuối cùng do người
   gán; người viết là ai thì ghi đúng người đó ở `nguoi_viet`.
2. **Điều khoản đúng phải có trong kho, và kiểm bằng tra chính xác** (số hiệu, số Điều), không bằng
   `make search`. Văn bản không có trong kho thì đổi câu hỏi, hoặc chuyển sang nhóm 4 với
   `co_can_cu = không`. **Không** đổi câu hỏi hay đổi nhãn vì hệ thống tìm không ra: đó chính là
   lỗi bộ kiểm thử phải đo được.
3. **Câu hỏi đứng một mình phải hiểu được.** Không dùng "quy định này", "điều trên", "văn bản đó".
4. **Không ghi số Điều trong câu hỏi** (trừ khi chính câu hỏi là hỏi về một Điều cụ thể, và tối đa
   3 câu như vậy). Người hỏi thật không biết số Điều.
5. **Không chép nguyên văn câu trong luật** làm câu hỏi; diễn đạt lại bằng lời thường.
6. **Đáp án mẫu phải đúng tại thời điểm snapshot (2026-10-01).** Điều khoản đã bị sửa thì lấy nội
   dung đang có hiệu lực; nhóm 3 thì lấy nội dung đúng tại `thoi_diem`.
7. **Nhóm 5 tự tính tay** từ công thức trong luật, ghi rõ giả thiết trong câu hỏi (mức lương, số
   giờ, số năm làm việc) để đáp án chỉ có một con số đúng.

---

## 5. Lưu ý từng nhóm

- **Nhóm 1:** một ý hỏi, một điều khoản. Tránh câu quá chung ("luật lao động quy định gì về tiền
  lương") vì không có một điều khoản đúng.
- **Nhóm 2:** chọn chỗ luật nói "theo quy định của Chính phủ" hoặc nghị định ghi "hướng dẫn Điều N
  của Bộ luật Lao động", rồi hỏi điều mà phải đọc cả hai mới trả lời đủ.
- **Nhóm 3:** dựa vào các cặp văn bản thay thế nhau trong kho, ví dụ lương tối thiểu vùng qua các
  nghị định, Luật Bảo hiểm xã hội 2014 và 2024. Câu hỏi nên có mốc thời gian cụ thể.
- **Nhóm 4:** câu ngoài phạm vi phải là câu pháp lý thật thuộc lĩnh vực khác (đất đai, hôn nhân,
  giao thông), không phải câu tán gẫu. Câu "không có căn cứ": trước hết xác định **văn bản nào điều
  chỉnh** vấn đề đó (ví dụ thuế thu nhập cá nhân: Luật Thuế TNCN, TT 111/2013/TT-BTC), rồi tra số hiệu
  từng văn bản đó trong kho (mục 1). Chỉ khi không văn bản nào có trong kho mới ghi `co_can_cu = không`;
  ghi các số hiệu đã tra vào `ghi_chu`. `make search` không ra không có nghĩa là kho không có: TT
  111/2013/TT-BTC có trong kho và trả lời được câu miễn thuế tiền làm thêm giờ.
- **Nhóm 5:** dùng số tròn dễ tính; ghi đơn vị; nếu luật có nhiều cách tính (theo giờ, theo sản
  phẩm) thì câu hỏi phải nói rõ cách nào.

---

## 6. Duyệt chéo

Viết xong 50 câu, **một thành viên khác** đọc lại từng câu:

1. Câu hỏi có tự nhiên, đứng một mình hiểu được không.
2. Mở đúng điều khoản ghi ở `dieu_khoan_dung` trên vbpl.vn (không dùng `make search`), kiểm điều khoản đó
   thật sự trả lời được câu hỏi và đáp án mẫu đúng.
3. Nhóm 5: tự tính lại, phải ra cùng con số.
4. Đồng ý thì ghi tên vào `nguoi_duyet`; không đồng ý thì ghi lý do vào `ghi_chu` để hai người thống
   nhất.

Ghi lại số câu hai người đồng ý ngay từ đầu trên tổng số câu: đây là tỷ lệ đồng thuận mà TODO yêu
cầu báo cáo.

---

## 7. Nộp

Xuất bảng tính ra CSV (UTF-8) giữ đúng tên cột của `data/testset/questions_template.csv`, đặt tên
`data/testset/questions_draft1.csv`, tạo branch và mở pull request. Công cụ đo chỉ đọc file CSV này;
tài liệu Word hay Markdown kèm theo chỉ để người đọc, không thay được CSV, và phải là file văn bản
thật (không đổi đuôi `.docx` thành `.md`).

Người phụ trách dữ liệu chạy `make testset` trên CSV (lệnh đã có trên `main`): lệnh đối chiếu chính
xác từng nhãn với kho và
báo nhãn nào không có (sai số hiệu, sai số Điều). Nhãn báo thiếu thì người viết sửa theo văn bản
gốc, không sửa theo kết quả `make search`. Đo Recall@k bằng `make search` / `make eval-retrieval`
chỉ chạy sau khi bộ câu hỏi đã chốt.

---

## 8. Đợt 2: mở rộng lên 160 câu

Đề cương mục 3.5 yêu cầu 150–200 câu. Đợt 1 có 50 câu; đợt 2 viết thêm **110 câu**, tổng 160. Bộ 50
câu đầu giữ nguyên, không sửa.

### 8.1. Vì sao cần đợt 2

Kết quả đo trên 50 câu (`docs/notes/retrieval-results.md`) chưa đủ để kết luận: tập dev chỉ có 12 câu,
nhóm 5 chỉ có 7 câu nên mỗi câu bằng 14 điểm phần trăm. Hai nhóm yếu nhất của hệ thống lại là hai
nhóm ít câu nhất:

- **Nhóm 3 (hiệu lực, thời điểm):** hệ thống tìm đúng loại văn bản nhưng chọn nhầm năm (hỏi lương
  tối thiểu ngày 30/06/2022 thì ra nghị định có hiệu lực từ 01/07/2022).
- **Nhóm 5 (tính toán):** có câu đúng khi không rerank, trượt khi có rerank.

Vì vậy đợt 2 **ưu tiên nhóm 3 và nhóm 5**. Đừng vì biết điểm yếu này mà viết câu "dễ" hay "khó" cho
hệ thống: viết câu người dùng thật sẽ hỏi, đúng như mục 4.

### 8.2. Số câu

| Nhóm | Đợt 1 | Thêm ở đợt 2 | Tổng | Ghi chú |
|---|---|---|---|---|
| 1 Một điều khoản | 15 | 25 | 40 | rải đều chủ đề ở mục 2, tránh trùng ý với 15 câu cũ |
| 2 Nhiều bước | 10 | 20 | 30 | |
| 3 Hiệu lực, thời điểm | 10 | **25** | 35 | ưu tiên |
| 4 Không trả lời được | 8 | 17 | 25 | khoảng một nửa ngoài phạm vi, một nửa lao động mà kho không có căn cứ |
| 5 Tính toán | 7 | **23** | 30 | ưu tiên |
| **Tổng** | **50** | **110** | **160** | |

Chia việc trong nhóm thì chia theo nhóm câu hỏi, mỗi người một vài nhóm, để người duyệt chéo (mục 6)
là người khác.

### 8.3. Gợi ý cho nhóm 3

Câu nhóm 3 hỏi **quy định nào áp dụng tại một ngày cụ thể**. Nhãn là điều khoản của văn bản **có hiệu
lực vào đúng ngày đó**, kể cả khi văn bản ấy nay đã hết hiệu lực. Điền cột `thoi_diem`.

Các chuỗi văn bản thay thế nhau có trong kho, dùng làm chỗ bắt đầu đọc (**kiểm lại trên vbpl.vn**:
quan hệ "thay thế" của nguồn có lúc sai hoặc chỉ thay một phần, ví dụ nguồn ghi Luật BHXH 41/2024 bị
Luật Việc làm 2025 thay thế là sai):

- Lương tối thiểu vùng: NĐ 103/2014 → 122/2015 → 153/2016 → 141/2017 → 157/2018 → 90/2019 →
  38/2022 → 74/2024 → 293/2025. Đợt 1 đã hỏi mức vùng I; đợt 2 hỏi vùng II–IV, hoặc nội dung khác
  của các nghị định này (đối tượng áp dụng, nguyên tắc áp dụng theo địa bàn).
- Xử phạt vi phạm hành chính về lao động: NĐ 95/2013 → 28/2020 → 12/2022 → 283/2026 (mức phạt một
  hành vi tại các thời điểm khác nhau).
- Bộ luật Lao động 2012 (10/2012/QH13) → 2019 (45/2019/QH14), kèm nghị định hướng dẫn 05/2015 →
  145/2020 (thời gian thử việc, giờ làm thêm tối đa, tuổi nghỉ hưu... trước và sau 01/01/2021).
- Tuổi nghỉ hưu cao hơn: NĐ 53/2015, 104/2020 → 83/2022.
- Mức đóng bảo hiểm xã hội vào quỹ tai nạn lao động: NĐ 44/2017, 143/2018 → 58/2020.
- Luật Bảo hiểm xã hội 58/2014/QH13 → 41/2024/QH15 (có hiệu lực 01/07/2025); Luật Việc làm
  38/2013/QH13 → 74/2025/QH15.
- Điều chỉnh lương hưu: NĐ 75/2024 → 162/2026.

Câu nhóm 3 tốt phải có mốc ngày làm thay đổi đáp án. Nên có cả câu mà mốc ngày nằm sát ngày chuyển
giao (ngày trước và ngày sau khi văn bản mới có hiệu lực), vì đó là chỗ hệ thống hay sai. Viết thêm
vài câu hỏi "văn bản X hiện còn hiệu lực không" mà đáp án là "đã bị văn bản Y thay thế từ ngày..."
(nhãn là điều khoản của văn bản Y quy định việc thay thế, thường là điều "Hiệu lực thi hành").

### 8.4. Gợi ý cho nhóm 5

Mỗi câu một con số đúng, tự tính tay (mục 4, quy tắc 7). Các công thức có trong kho:

- Tiền làm thêm giờ ngày thường, ngày nghỉ hằng tuần, ngày lễ, ban đêm: BLLĐ 45/2019 Điều 98, NĐ
  145/2020 Điều 55–57.
- Trợ cấp thôi việc, trợ cấp mất việc làm: BLLĐ Điều 46, 47; NĐ 145/2020 Điều 8.
- Số ngày nghỉ hằng năm, tăng theo thâm niên, làm chưa đủ 12 tháng: BLLĐ Điều 113, 114; NĐ
  145/2020 Điều 66.
- Bồi thường khi chấm dứt hợp đồng trái pháp luật: BLLĐ Điều 40, 41.
- Tiền lương ngừng việc: BLLĐ Điều 99.
- Chế độ thai sản, ốm đau, lương hưu: Luật BHXH 41/2024/QH15 (đúng tại snapshot 2026-10-01).

Nên có câu cần **nhiều bước tính** (ví dụ làm thêm vào ban đêm của ngày nghỉ hằng tuần: Điều 98 Khoản
1 và Khoản 3). Hai Khoản của cùng một Điều ghi thành hai nhãn riêng: `45/2019/QH14 Điều 98 Khoản 1;
45/2019/QH14 Điều 98 Khoản 3`. Giả thiết (mức lương, số giờ, số năm) phải đủ để chỉ có một đáp án.

### 8.5. Cách nộp đợt 2

1. **Viết tiếp vào cùng file** `data/testset/questions_draft1.csv`, thêm dòng ở cuối, không sửa 50 dòng
   cũ. Công cụ đo chỉ đọc một file này. Nháp bằng gì cũng được (Google Sheet, Word, Markdown), nhưng
   thứ nộp là các dòng CSV. Bản đọc `questions_draft1_reference.md` là tùy chọn: muốn có thì viết thêm
   phần đợt 2 vào cuối file đó; công cụ không đọc nó, nên `.md` không thay được CSV.
2. **Đánh số tiếp theo nhóm:** nhóm 1 bắt đầu từ `q1-16`, nhóm 2 từ `q2-11`, nhóm 3 từ `q3-11`, nhóm 4 từ
   `q4-09`, nhóm 5 từ `q5-08`. Không dùng lại id cũ: dev/test được chia theo id, đổi id là đổi tập.
3. Tạo branch `data/testset-batch2` từ `main`, có thể nộp nhiều lần (ví dụ mỗi nhóm một PR) để người
   duyệt đọc vừa sức.
4. Trong mô tả PR ghi: số câu theo nhóm, ai viết, ai duyệt, **tỷ lệ đồng thuận** khi duyệt chéo (mục 6).
5. Người phụ trách dữ liệu chạy `make testset`: nhãn nào báo thiếu thì người viết sửa theo văn bản gốc.

Không chạy `make search` hay `make eval-retrieval` khi đang viết hoặc duyệt (nguyên tắc ở đầu tài liệu).

CSV đi qua các lệnh theo thứ tự này; `make search` không nằm trong đó:

| Lệnh | Đọc | Làm gì | Khi nào |
|---|---|---|---|
| `make testset` | `questions_draft1.csv` | so từng nhãn với kho theo số hiệu và số Điều (tra chính xác, không truy xuất), ghi `questions.jsonl` | lúc nộp |
| `make eval-retrieval` | `questions.jsonl` | đo Recall@k, MRR, nDCG | sau khi bộ câu hỏi đã chốt |
| `make search Q="..."` | một câu gõ tay | chạy truy xuất thử một câu, không đọc CSV | không dùng khi viết hoặc duyệt |


---

## 9. Câu biến thể viết tắt (deviation #37)

Biến thể viết tắt dùng để đo bước mở rộng viết tắt của truy xuất, không phải câu hỏi mới. Mỗi biến
thể là bản viết tắt của **một** câu có sẵn, theo cách người dùng thật gõ ("NLĐ bị sa thải có được
TCTV không").

- **Cột `bien_the_cua`:** ghi id câu gốc (ví dụ `q1-16`). Câu thường để trống.
- **`id` của biến thể** là id câu gốc thêm chữ `v`: câu gốc `q1-16` thì biến thể `q1-16v`. Mỗi câu
  gốc một biến thể.
- **Chép nguyên từ câu gốc:** `dieu_khoan_dung`, `gia_tri_so`, `don_vi`, `route_ky_vong`,
  `co_can_cu`, `thoi_diem`; `dap_an_mau` giữ ý của câu gốc. Chỉ đổi `cau_hoi`.
- **Split dùng chung với câu gốc**, không băm id riêng: câu gốc ở dev thì biến thể ở dev.
- Dùng đúng các viết tắt có trong `src/lawrag/retrieval/abbreviations.py`; viết tắt ngoài bảng thì
  phép đo có và không mở rộng sẽ ra như nhau.
- **`make testset` kiểm:** câu gốc tồn tại và không phải biến thể, cùng split, `gold`,
  `numeric_answer`, `as_of`, `expected_route`, `has_basis` giống hệt câu gốc; sai thì lệnh báo lỗi
  và không ghi `questions.jsonl`.
- **Biến thể không tính vào bộ câu độc lập.** `make testset` in tách "160 câu độc lập + N biến
  thể". Mọi lệnh đo (`eval-retrieval`, `eval-tune`, `baseline-dev`, `agent-dev`, `eval-citations`)
  mặc định bỏ biến thể vì `read_questions` loại chúng; chỉ
  `make eval-retrieval ARGS="--only-variants"` đo riêng.
- Quy tắc viết vẫn như mục 4: người viết tự viết, người khác duyệt chéo.

## 10. Bộ câu hỏi lại (HITL)

Bộ chính không có câu nào cần hỏi lại, nên chỉ đo được "không hỏi lại khi không cần". Bộ này đo chiều
ngược lại: câu thật sự thiếu chi tiết của người hỏi thì hệ thống có hỏi lại không, hỏi đúng chi tiết
không, và sau khi được trả lời bổ sung thì có trả lời đúng không. Bộ nằm ở file riêng
`data/testset/questions_hitl.csv` (đã có dòng tiêu đề), không gộp vào `questions_draft1.csv`.

### 10.1. Câu như thế nào thì cần hỏi lại

Câu hỏi về pháp luật lao động mà **câu trả lời đúng khác nhau tùy một chi tiết hoàn cảnh của người
hỏi**, và câu hỏi không nêu chi tiết đó. Ví dụ: "Lương tối thiểu vùng của tôi là bao nhiêu?" (thiếu nơi
làm việc), "Tôi nghỉ việc thì có được trợ cấp thôi việc không?" (thiếu ai chấm dứt hợp đồng, làm bao
lâu, đã đóng bảo hiểm thất nghiệp chưa).

Không viết:
- câu thiếu **thông tin pháp luật** (văn bản nào áp dụng, quy định nào còn hiệu lực): đó là việc của hệ
  thống, không phải người hỏi;
- câu trả lời được có điều kiện mà không cần hỏi (ví dụ "nghỉ thai sản bao lâu" có thể trả lời chung);
- câu trùng hoặc gần trùng câu nào trong `questions_draft1.csv`.

### 10.2. Các cột

Như bảng chính (mục 3), thêm hai cột cuối:

| Cột | Ghi gì |
|---|---|
| `id` | `h<nhóm>-NN`, ví dụ `h1-01`, `h5-03`; nhóm theo loại câu sau khi đã đủ chi tiết |
| `route_ky_vong` | luôn là `hỏi lại` |
| `co_can_cu` | `có` (sau khi bổ sung thì kho phải có căn cứ) |
| `dieu_khoan_dung`, `dap_an_mau`, `gia_tri_so`, `don_vi`, `thoi_diem` | của câu trả lời **sau khi** người hỏi đã bổ sung chi tiết, theo đúng câu ở cột `tra_loi_bo_sung` |
| `chi_tiet_thieu` | từ khóa của chi tiết còn thiếu, phân cách bằng `;`, ví dụ `vùng; tỉnh; thành phố; nơi làm việc`. Câu hệ thống hỏi lại được tính là đúng chi tiết khi chứa ít nhất một từ khóa, nên ghi đủ các cách nói thường gặp |
| `tra_loi_bo_sung` | một câu người hỏi trả lời khi được hỏi lại, nêu đúng chi tiết thiếu, ví dụ `Tôi làm ở quận Cầu Giấy, Hà Nội` |

Nhãn và đáp án lấy từ nguyên văn luật như mục 4, kiểm có trong kho bằng tra chính xác, **không dùng
`make search`** hay câu trả lời của hệ thống.

### 10.3. Số câu và cách nộp

10–15 câu, rải đủ các nhóm 1, 2, 3, 5 (nhóm 4 không có căn cứ nên không dùng). Điền vào
`data/testset/questions_hitl.csv`, chạy `make testset-hitl` cho tới khi không còn lỗi, rồi mở PR. Không
sửa `questions_draft1.csv` trong cùng PR.
