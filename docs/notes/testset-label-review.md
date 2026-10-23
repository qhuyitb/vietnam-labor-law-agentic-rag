# Soát tay nhãn q5-01

Việc của TODO GĐ 4 (bản cơ sở): bản cơ sở trả lời q5-01 bằng NĐ 145/2020 Điều 57 thay vì BLLĐ
Điều 98 của nhãn. Soát từ nguyên văn trong `data/processed/chunks.jsonl` (snapshot 2026-10-01),
không dựa vào kết quả hệ thống.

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

**Thay đổi:** `data/testset/questions_draft1.csv` (cột `dieu_khoan_dung` của q5-01) thành
`45/2019/QH14 Điều 98 Khoản 1; 145/2020/NĐ-CP Điều 55 Khoản 1`, rồi `make testset` sinh lại
`questions.jsonl` (160 câu, không lỗi nhãn, chỉ dòng q5-01 đổi).

**Ảnh hưởng tới số đo:** q5-01 thuộc dev và nay có hai nhãn, nên Recall@k, nDCG và citation
recall của q5-01 trong các lượt đo trước (`docs/results/retrieval/`, `docs/results/citation-validation/`)
không so trực tiếp được với lượt đo sau khi đổi nhãn. Chạy lại `make eval-retrieval` khi cần số mới.
