# Soát tay nhãn bộ kiểm thử

Nhãn lấy từ nguyên văn trong `data/processed/chunks.jsonl` (snapshot 2026-10-01), không từ kết quả
của hệ thống. Mỗi đợt soát một mục `##`; lần sau ghi tiếp vào cùng file.

## Đợt 1: q5-01 (2026-10-23)

Việc của TODO GĐ 4 (bản cơ sở): bản cơ sở trả lời q5-01 bằng NĐ 145/2020 Điều 57 thay vì BLLĐ
Điều 98 của nhãn.

**Câu hỏi:** lương 50.000 đồng/giờ, làm thêm 2 giờ vào **ban ngày** của ngày làm việc bình thường,
tiền làm thêm tối thiểu? Đáp án 150.000 đồng (50.000 × 150% × 2).

| Điều khoản | Nội dung (nguyên văn rút gọn) | Kết luận |
|---|---|---|
| BLLĐ 45/2019 Điều 98 Khoản 1 điểm a | "Vào ngày thường, ít nhất bằng 150%" | Giữ (nhãn cũ) |
| NĐ 145/2020 Điều 55 Khoản 1 | Công thức "Tiền lương giờ thực trả … x Mức ít nhất 150% hoặc 200% hoặc 300% x Số giờ làm thêm"; mức 150% "áp dụng đối với giờ làm thêm vào ngày thường" | **Thêm vào nhãn**: hướng dẫn chi tiết Điều 98 khoản 1 và cho đúng phép tính của đáp án |
| NĐ 145/2020 Điều 57 | "Tiền lương làm thêm giờ vào **ban đêm**", dẫn chiếu khoản 3 Điều 98 | **Không thêm**: chỉ áp dụng khi làm thêm vào ban đêm, câu hỏi nói ban ngày |

Điều 57 là nhãn của q5-05 (làm thêm ban đêm), không phải của q5-01. Bản cơ sở trích nhầm vì cùng
chủ đề "làm thêm giờ"; câu trả lời của nó ("100.000 đồng") cũng sai số, đó là lỗi sinh, không liên
quan tới nhãn.

## Đợt 2: soát cả nhóm 5 theo quy tắc chung (2026-10-24, theo review PR)

**Quy tắc (người duyệt chốt):** câu tính toán nào có Nghị định hướng dẫn công thức thì nhãn gồm cả
Luật lẫn Nghị định, giống q5-05/q5-12 (Luật Điều 98 Khoản 3 + NĐ 145/2020 Điều 57).

**Cách soát:** với mỗi câu, tìm Điều của Nghị định hướng dẫn điều luật đã gắn nhãn, theo hai cách:
(1) tiêu đề Điều của NĐ 145/2020/NĐ-CP và NĐ 158/2025/NĐ-CP; (2) các Điều của NĐ 145/2020 có câu
"Điều N của Bộ luật" với N là điều luật của câu hỏi. Cách này có thể sót Điều hướng dẫn không nêu số
Điều luật hoặc tiêu đề khác từ khóa; người duyệt đối chiếu lại trên vbpl.vn khi cần.

Trạng thái: **Huy chốt** = đã nêu trong review của PR; **đề xuất** = người soát đề xuất theo quy tắc
trên, chờ người duyệt xác nhận.

| Câu | Tập | Nhãn Luật | Nghị định hướng dẫn tìm thấy (nguyên văn rút gọn) | Kết luận |
|---|---|---|---|---|
| q5-01 | dev | BLLĐ Đ98 K1 | NĐ 145/2020 Đ55 K1 (công thức, 150%/200%/300%) | Thêm Đ55 K1 (đợt 1, đã duyệt) |
| q5-02 | dev | BLLĐ Đ98 K1 (200%) | NĐ 145/2020 Đ55 K1 | **Thêm** Đ55 K1 (Huy chốt) |
| q5-03 | test | BLLĐ Đ98 K1 (300%) | NĐ 145/2020 Đ55 K1 | **Thêm** Đ55 K1 (Huy chốt) |
| q5-04 | test | BLLĐ Đ98 K2 (làm việc ban đêm) | NĐ 145/2020 Đ56: "Tiền lương làm việc vào ban đêm theo khoản 2 Điều 98 của Bộ luật Lao động, được tính theo công thức sau" | **Thêm** Đ56 (Huy chốt) |
| q5-05 | test | BLLĐ Đ98 K3 | NĐ 145/2020 Đ57 | Đã có |
| q5-06 | test | BLLĐ Đ46 | NĐ 145/2020 Đ8: K1 "chi trả trợ cấp thôi việc theo quy định tại Điều 46", K3 cách xác định thời gian làm việc để tính trợ cấp | **Thêm** Đ8 (đề xuất; cùng chủ đề và cùng nhãn với q5-14, q5-15, q5-16. Đ8 không có công thức mà chỉ hướng dẫn cách xác định thời gian tính, nên cần người duyệt cân nhắc) |
| q5-07 | test | BLLĐ Đ114 | NĐ 145/2020 Đ66 (cách tính ngày nghỉ hằng năm trong trường hợp đặc biệt) chỉ nhắc Điều 114 ở trường hợp thời gian làm việc tại cơ quan nhà nước; câu hỏi là trường hợp thông thường | Không thêm |
| q5-08 | dev | BLLĐ Đ98 K1 (150%) | NĐ 145/2020 Đ55 K1 | **Thêm** Đ55 K1 (Huy chốt) |
| q5-09 | test | BLLĐ Đ98 K1 (200%) | NĐ 145/2020 Đ55 K1 | **Thêm** Đ55 K1 (Huy chốt) |
| q5-10 | dev | BLLĐ Đ98 K1 (300%) | NĐ 145/2020 Đ55 K1 | **Thêm** Đ55 K1 (Huy chốt) |
| q5-11 | test | BLLĐ Đ98 K2 | NĐ 145/2020 Đ56 | **Thêm** Đ56 (Huy chốt) |
| q5-12 | test | BLLĐ Đ98 K3 | NĐ 145/2020 Đ57 | Đã có |
| q5-13 | test | BLLĐ Đ46 | NĐ 145/2020 Đ8 (như q5-06) | **Thêm** Đ8 (đề xuất, cùng lưu ý với q5-06) |
| q5-14 | test | BLLĐ Đ46 | NĐ 145/2020 Đ8 K3 | Đã có |
| q5-15, q5-16 | test | BLLĐ Đ47 | NĐ 145/2020 Đ8 (K2: trợ cấp mất việc làm theo Điều 47) | Đã có |
| q5-17, q5-18 | test | BLLĐ Đ113 | NĐ 145/2020 Đ66 | Đã có |
| q5-19 | test | BLLĐ Đ113 K1, Đ114 | Đ66 là trường hợp đặc biệt, Đ67 (tiền tàu xe, tiền lương ngày nghỉ) không phải công thức số ngày; câu hỏi là 12 tháng bình thường và 6 năm thâm niên | Không thêm |
| q5-20 | test | BLLĐ Đ102 K3 | Không có Điều nào của NĐ 145/2020 dẫn chiếu Điều 102 Bộ luật | Không thêm |
| q5-21 | dev | BLLĐ Đ41 | NĐ 145/2020 Đ73 (khiếu nại kỷ luật lao động) và Đ89 (lao động giúp việc gia đình) chỉ nhắc Điều 41 trong ngữ cảnh khác, không có công thức | Không thêm |
| q5-22 | test | BLLĐ Đ99 | Không có Điều nào của NĐ 145/2020 dẫn chiếu Điều 99 Bộ luật | Không thêm |
| q5-23 | test | Luật BHXH 41/2024 Đ45 K2, K5 | NĐ 158/2025 Đ42 chỉ là quy định chuyển tiếp (ốm đau, thai sản theo Luật BHXH 58/2014) | Không thêm |
| q5-24 đến q5-29 | q5-28 dev, còn lại test | Luật BHXH 41/2024 Đ66 K1 | NĐ 158/2025 Đ13: "Mức lương hưu hằng tháng thực hiện theo quy định tại Điều 66 của Luật Bảo hiểm xã hội và được quy định chi tiết như sau: 1. Mức lương hưu hằng tháng … được tính bằng tỷ lệ hưởng lương hưu hằng tháng nhân với mức bình quân tiền lương làm căn cứ đóng bảo hiểm xã hội" | **Thêm** NĐ 158/2025 Đ13 K1 (đề xuất) |
| q5-30 | dev | (nhãn đã là nghị định) NĐ 58/2020 Đ4 K1, NĐ 158/2025 Đ43 K2 | — | Đã có |

**Thay đổi:** `data/testset/questions_draft1.csv` (cột `dieu_khoan_dung` của 15 câu ở đợt này), rồi
`make testset` sinh lại `questions.jsonl`: 160 câu, không lỗi nhãn, 135 câu đo truy xuất, 15 dòng đổi.

## Ảnh hưởng tới số đo

Câu đổi nhãn qua cả hai đợt (16 câu). Với các câu này Recall@k, nDCG và citation recall trong các
lượt đo trước (`docs/results/retrieval/`, `docs/results/citation-validation/`) không so trực tiếp
được với lượt đo sau khi đổi nhãn, vì `recall_at` chia cho số nhãn của câu:

| Tập | Câu | Thêm nhãn |
|---|---|---|
| dev (5 câu) | q5-01, q5-02, q5-08, q5-10 | NĐ 145/2020 Đ55 K1 |
| | q5-28 | NĐ 158/2025 Đ13 K1 |
| test (11 câu) | q5-03, q5-09 | NĐ 145/2020 Đ55 K1 |
| | q5-04, q5-11 | NĐ 145/2020 Đ56 |
| | q5-06, q5-13 | NĐ 145/2020 Đ8 |
| | q5-24, q5-25, q5-26, q5-27, q5-29 | NĐ 158/2025 Đ13 K1 |

Số đo dev nhóm 5 (7 câu có nhãn, trong đó 5 câu đổi) và cả bảng tune trên dev (`eval-tune`) cần chạy
lại trước khi so với các lượt cũ. Lượt đo graph agentic 23/10 chấm trích dẫn theo nhãn cũ nên số
precision/recall của nhóm 5 cũng không so được với lượt chạy sau này.
