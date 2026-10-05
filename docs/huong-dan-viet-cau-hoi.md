# Hướng dẫn viết bộ câu hỏi kiểm thử (đợt 1: 50 câu)

Tài liệu cho người viết câu hỏi. Bộ câu hỏi dùng để đo hệ thống có **tìm đúng điều luật** và
**trả lời đúng** không, nên mỗi câu phải có đáp án là điều khoản cụ thể nằm trong kho dữ liệu của
nhóm. Quy định gốc ở đề cương mục 3.5; tiến độ ở `TODO.md`, GĐ 2, mục "Bộ kiểm thử (đợt 1)".

Kho dữ liệu dùng để đối chiếu là **snapshot 2026-10-01**: 2.156 văn bản trung ương về lao động lấy
từ vbpl.vn.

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

Người phụ trách dữ liệu chạy `make testset` trên CSV (lệnh nằm ở branch `feature/retrieval-eval`, vào
`main` cùng bước đo Recall): lệnh đối chiếu chính xác từng nhãn với kho và
báo nhãn nào không có (sai số hiệu, sai số Điều). Nhãn báo thiếu thì người viết sửa theo văn bản
gốc, không sửa theo kết quả `make search`. Đo Recall@k bằng `make search` / `make eval-retrieval`
chỉ chạy sau khi bộ câu hỏi đã chốt.
