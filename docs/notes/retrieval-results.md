# Kết quả đánh chỉ mục và truy xuất

Số liệu chạy thật của GĐ 3. Cách chạy ở `docs/huong-dan-chay.md` mục 3.2.

## Đánh chỉ mục toàn kho (snapshot 2026-10-01)

| | |
|---|---|
| Ngày chạy | 2026-10-01 |
| Đầu vào | `data/processed/chunks.jsonl`, 32.715 chunk, sha256 `8b832428…5b2d` |
| Mô hình | `BAAI/bge-m3` (FlagEmbedding, fp16 trên GPU), dense 1024 chiều + sparse |
| Máy | Vast.ai, 1× RTX 3090 24 GB, Xeon E5 v4, Đài Loan; $0,25/giờ |
| Batch | 32 |
| Qdrant | 1.12.4 trên máy cá nhân, ghi qua SSH tunnel ngược (`ssh -C -R 6333:...`), mạng 4G |
| Thời gian embedding + upsert | 4 phút 30 giây cho 16.096 chunk ngắn đầu tiên, rồi 8 phút 41 giây cho 16.619 chunk còn lại (`--resume`); tổng khoảng 13 phút |
| Kết quả | 32.715 point, trạng thái `green`, 8 segment, đủ 8 payload index |

Kiểm tra sau khi nạp (ở máy cá nhân): mọi `chunk_id` trong `chunks.jsonl` đều có point với đúng
`point_id` (thiếu 0, sai 0); 200 point lấy ngẫu nhiên có vector dense 1024 chiều đã chuẩn hóa,
sparse khác rỗng, payload dựng lại được `Chunk`.

So với CPU trên máy cá nhân (Inspiron 16 5620): 50 chunk đầu tiên mất 51 giây, khoảng 1 chunk/giây,
toàn kho ước hơn 9 giờ.

Hai sự cố trong lần chạy, đã ghi cách tránh vào hướng dẫn:

- Lần đầu dừng ở 16.096 point vì Qdrant trên máy cá nhân báo `Too many open files` (RocksDB, giới
  hạn mặc định 1024 file của Docker). Đã nâng `ulimits.nofile` lên 65535 trong
  `docker/docker-compose.yml`, khởi động lại Qdrant, chạy tiếp bằng `--resume`; không mất point nào.
- Mạng công ty chặn SSH ở cổng khác 22 (treo ở `banner exchange`), nên ba máy Vast đầu tiên tưởng
  là hỏng. Chạy bằng 4G thì thông.

## Truy xuất thử trên CPU (2026-10-02)

Lệnh `make search` (`src/lawrag/retrieval/search.py`), cấu hình mặc định: top_k 20 mỗi nhánh, RRF
k 60, giữ 8 sau rerank, chỉ điều khoản còn hiệu lực. Máy cá nhân 16 nhân, 15 GB RAM, không GPU.
Ba câu chạy hai lần, kết quả và thứ tự giống hệt nhau.

| Chặng | Thời gian |
|---|---|
| Nạp BGE-M3 và bge-reranker-v2-m3 | 10–14 s, một lần |
| Dense (gồm embedding câu hỏi) | 0,26–0,35 s |
| Sparse (gồm embedding câu hỏi lần nữa) | 0,21–0,30 s |
| Rerank 29 ứng viên sau RRF | 83–118 s |

| Câu hỏi | Điều đúng | Hạng |
|---|---|---|
| làm thêm giờ vào ban đêm được trả lương thế nào | BLLĐ 45/2019 Điều 98 | 1 |
| người lao động nghỉ việc được trợ cấp thôi việc bao nhiêu | BLLĐ 45/2019 Điều 46 | 5 |
| lao động nữ được nghỉ thai sản mấy tháng | BLLĐ 45/2019 Điều 139 | 1 |

Nhận xét:

- Toàn bộ thời gian nằm ở rerank. `CrossEncoder` lấy độ dài tối đa của tokenizer là 8.192 token,
  nên chunk dài được chấm nguyên văn. Thử riêng câu đầu với `max_length=512`: rerank còn 43 s
  (từ 111 s), top 3 vẫn là BLLĐ Điều 98, NĐ 145/2020 Điều 57, NĐ 05/2015 Điều 25. Vẫn quá chậm cho
  hỏi đáp: bge-reranker-v2-m3 (568 triệu tham số) nặng với CPU. Chưa chọn hướng xử lý (TODO GĐ 3).
- Embedding câu hỏi hai lần (nhánh dense và nhánh sparse mỗi nhánh tự gọi) chỉ tốn khoảng 0,25 s,
  chưa đáng sửa.
- Câu trợ cấp thôi việc: hạng 1 là văn bản cũ `06 TC/HCVX` (thập niên 1960) mà nguồn ghi còn hiệu
  lực, hạng 2–3 là NĐ 178/2024 về chính sách nghỉ thôi việc của cán bộ, công chức. Văn bản rất cũ
  được nguồn để "còn hiệu lực" chen lên đầu là vấn đề cần đo bằng bộ kiểm thử trước khi sửa.
- Văn bản BLLĐ hiện ra với trạng thái `expired_partial` (hết hiệu lực một phần) là đúng nguồn;
  bộ lọc mặc định giữ loại này vì phần lớn Điều vẫn còn hiệu lực.

### Rerank xếp theo độ dài (2026-10-02, chiều)

Nguyên nhân chính của 83–118 s là đệm: sentence-transformers gửi cả 29 ứng viên trong một lô và
đệm mọi cặp tới cặp dài nhất. 29 ứng viên của câu làm thêm giờ ban đêm dài 132–1.193 token (đo bằng
tokenizer của reranker), nên cả lô bị tính như 29 × 1.193 token. Xếp cặp theo độ dài rồi chấm từng
cặp (lô 1) thì mỗi cặp chỉ tốn đúng độ dài của nó, không cắt chữ nào:

| Cách chấm (cùng 29 ứng viên câu 1) | Thời gian | Điểm | Top 8 |
|---|---|---|---|
| Lô 32, không xếp (cũ) | 116 s | | |
| Xếp theo độ dài, lô 4 | 48 s | chênh 0,0000 | trùng |
| Xếp theo độ dài, lô 1 (đang dùng) | 42 s | trùng | trùng |
| Cắt 512 token (thử, không dùng) | 43 s | đổi | top 3 đổi thứ tự |

Chạy lại ba câu với `make search` sau khi sửa: rerank 37,7 / 39,6 / 41,1 s (trước 117,9 / 92,8 /
82,7 s), 8 chunk mỗi câu trùng từng hạng với lần chạy cũ. Không cắt 512 token vì 18,1% chunk dài
hơn 512 token (trên 3.000 chunk mẫu: trung vị 253, p90 661, dài nhất 2.128 token; chỉ 1,2% dài hơn
1.024).

Khoảng 40 s còn lại là giới hạn tính toán: khoảng 12 nghìn token mỗi câu qua mô hình 568 triệu tham
số. TEI bản CPU không chạy được mô hình này trên máy 15 GB (OOM ở warm-up, deviation #30). Nhanh hơn
nữa chỉ còn bớt ứng viên, đổi mô hình nhỏ hơn, hoặc chạy trên GPU.

Recall@k, MRR, nDCG trên bộ kiểm thử: xem mục dưới.

## Recall@k, MRR, nDCG trên bộ 50 câu đợt 1 (2026-10-05)

| | |
|---|---|
| Lệnh | `make eval-retrieval` (ba cấu hình, `--split all`) |
| Kết quả | `docs/results/retrieval/2026-10-05T1505-all.json`, có thứ hạng nhãn và 8 chunk trả về của từng câu |
| Kho | 32.731 chunk, index `index-2026-10-01-v2` (embedding 8.192 token, đánh lại 2026-10-05), trước bản sửa hiệu lực cấp Điều (#40); v2 đã xóa khỏi HF, `index-2026-10-01-v3` cùng vector nhưng payload đã sửa |
| Cấu hình | top_k 20 mỗi nhánh, RRF k 60, giữ 8 sau rerank; reranker chạy CPU trong tiến trình |
| Bộ câu hỏi | 42 câu có nhãn (nhóm 4 ngoài phạm vi không có nhãn): dev 12, test 30. Nhóm 3 tắt bộ lọc hiệu lực (`validity="all"`), các nhóm khác chỉ giữ điều khoản còn hiệu lực |

Ba cấu hình: `semantic` (chỉ dense, cấu hình so sánh số 2), `no-rerank` (dense + sparse + RRF),
`hybrid` (thêm rerank, cấu hình số 3). Recall tính theo nhãn: câu có hai nhãn mà trúng một thì được
0,5.

| Cấu hình | R@1 | R@3 | R@5 | R@8 | MRR | nDCG@5 | s/câu |
|---|---|---|---|---|---|---|---|
| semantic | 0,39 | 0,54 | 0,68 | 0,79 | 0,56 | 0,57 | 0,3 |
| no-rerank | 0,45 | 0,62 | 0,69 | 0,74 | 0,62 | 0,62 | 0,7 |
| hybrid | **0,49** | 0,60 | **0,74** | **0,82** | **0,66** | **0,64** | 52 |

Recall@5 theo nhóm và theo split:

| | n | semantic | no-rerank | hybrid |
|---|---|---|---|---|
| Nhóm 1 (một điều luật) | 15 | 0,93 | 0,93 | **1,00** |
| Nhóm 2 (nhiều văn bản) | 10 | 0,75 | 0,70 | **0,80** |
| Nhóm 3 (theo thời điểm) | 10 | 0,20 | 0,10 | **0,50** |
| Nhóm 5 (tính toán) | 7 | 0,71 | **1,00** | 0,43 |
| dev | 12 | 0,67 | **0,83** | 0,75 |
| test | 30 | 0,68 | 0,63 | **0,73** |

Cỡ mẫu nhỏ: một câu bằng 2,4 điểm trên toàn bộ, 14 điểm trong nhóm 5, 8 điểm trên dev. Chênh lệch
dưới vài câu chưa nói lên điều gì.

Nhận xét:

- **Nhóm 3: tìm đúng loại văn bản nhưng sai thời điểm.** Mọi câu lương tối thiểu vùng đều lấy được
  các nghị định lương tối thiểu, nhưng retriever không đối chiếu ngày hiệu lực nên hay chọn nghị
  định kế tiếp: hỏi ngày 30/06/2022 (đáp án NĐ 90/2019) thì hạng 1 là NĐ 38/2022, có hiệu lực từ
  01/07/2022; hỏi 30/06/2024 ra NĐ 74/2024; hỏi 31/12/2025 ra NĐ 293/2025. Câu q3-09 (Luật BHXH
  áp dụng ngày 30/06/2025) trượt cả hai nhãn, top 8 là NĐ 157/2025 và 158/2025. Rerank giúp nhóm này
  nhiều nhất (R@5 0,10 lên 0,50). Phần còn lại là việc của Agent (`get_document_status`,
  `filter_validity`), không sửa ở tầng truy xuất.
- **Nguồn ghi sai hiệu lực ở cả chuỗi nghị định lương tối thiểu, và cạnh thay thế không đủ để
  sửa.** NĐ 122/2015, 141/2017, 157/2018, 90/2019 đều đã bị nghị định năm sau thay thế nhưng nguồn
  vẫn ghi `in_force`, nên lọt qua bộ lọc mặc định như văn bản còn hiệu lực; Luật BHXH 41/2024 vẫn bị
  ghi `expired_total` (deviation #4). Trong `relations.jsonl`, 141/2017 và 157/2018 có cạnh "được
  thay thế" (mã 12) và đã nằm trong `validity_conflicts.txt`; **122/2015 và 90/2019 thì không có
  cạnh nào** (nguồn thiếu cạnh 153/2016 → 122/2015 và 38/2022 → 90/2019). Vậy `filter_validity` đối
  chiếu cạnh 1/10/12 chỉ bắt được một nửa chuỗi này; cần thêm tín hiệu khác, ví dụ văn bản cùng
  loại, cùng tên, ban hành sau và đang có hiệu lực.
- **Rerank làm tệ câu tính toán và đẩy Điều luật gốc xuống.** Với câu kiểu "lương 50.000 đồng/giờ,
  làm thêm 2 giờ...", reranker ưu tiên chunk hướng dẫn có ví dụ tính tiền (TT 23/2015 Điều 6,
  NĐ 145/2020 Điều 55) thay vì BLLĐ Điều 98: q5-03 và q5-07 rớt khỏi top 8 trong khi `no-rerank` xếp
  hạng 1 và 4. Nhóm 2 cũng vậy: BLLĐ Điều 98 từ hạng 1–3 xuống hạng 4–8, nghị định hướng dẫn lên
  hạng 1.
- **Rerank trên CPU khoảng 52 s mỗi câu**, đúng với đo đạc trước (mục "Rerank xếp theo độ dài").
  Chấp nhận được cho eval; demo phải chạy TEI trên GPU (deviation #30).
- **Ngưỡng fine-tune** (`docs/fine-tune-embedding.md`): Recall@5 trên dev là 0,75 với `hybrid`, 0,83
  với `no-rerank`, rơi vào khoảng "thử chỉnh trước". Nhưng dev chỉ có 12 câu, nên **hoãn tune và
  quyết định fine-tune tới khi bộ kiểm thử đủ 150–200 câu**; số liệu này giữ làm baseline cấu hình
  số 3 cho báo cáo.

### Chạy lại sau bản sửa hiệu lực cấp Điều (2026-10-07)

| | |
|---|---|
| Kết quả | `docs/results/retrieval/2026-10-07T1104-all.json` |
| Khác lần 2026-10-05 | payload Qdrant sau PR #40 (index `index-2026-10-01-v3`, cùng vector); cấu hình, bộ câu hỏi, cách tính giữ nguyên |

Số tổng gần như không đổi. Chỉ `semantic` nhích nhẹ: R@3 0,54 → 0,56, MRR 0,56 → 0,56 (+0,002).
`no-rerank` và `hybrid` giữ nguyên mọi con số.

So từng câu (42 câu × 3 cấu hình):

- 11 danh sách top 8 đổi, nhưng chỉ một nhãn đổi hạng: q1-14 `semantic` từ hạng 4 lên 3, vì NĐ 41/CP
  Điều 10 (hết hiệu lực toàn bộ) không còn chiếm hạng 1.
- Cả 6 lượt chunk đã chết lọt top 8 ở lần trước đều đã bị loại (41/CP Điều 10, 195/CP Điều 5, một văn
  bản "Không số" Điều 73). Lần này không còn chunk nào mang `expired_total` trong top 8 của các nhóm
  lọc mặc định.
- Các danh sách khác đổi do dây chuyền: một chunk chết rời nhóm 20 ứng viên làm thứ tự RRF và rerank
  của phần còn lại xê dịch.

Ba điều bất thường còn lại, không phải lỗi code mà là dữ liệu hiệu lực của nguồn:

- **Văn bản đã bị thay thế nhưng nguồn vẫn ghi còn hiệu lực chiếm khoảng 18% chỗ trong top 8.** Với
  `hybrid` là 45/256 chỗ ở các nhóm lọc mặc định, 3/32 câu có hạng 1 là văn bản loại này. Pipeline
  **đã biết** cả 105 văn bản này (`validity_conflicts.txt`, dòng "ghi còn hiệu lực nhưng đã có văn bản
  bãi bỏ hoặc thay thế"), nhưng bộ lọc mặc định chỉ đọc `eff_effect` nên vẫn giữ. Hay gặp nhất:
  TT 19/2014/TT-BLĐTBXH (16 chỗ, bị TT 175025 bãi bỏ, mã 1), NĐ 27/2014/NĐ-CP (11 chỗ, bị NĐ
  145/2020 thay thế, mã 12), TT 54/2015, NĐ 97/1998, NĐ 28/2020. Mã 12 là thay thế cả văn bản; mã 1
  có thể chỉ bãi bỏ một phần, nên không gộp chung được.
- **Văn bản rất cũ ghi còn hiệu lực:** 14% chỗ của `hybrid` là văn bản ban hành trước 2013, có văn bản
  thập niên 1990 hướng dẫn Bộ luật Lao động 1994 (TT 7/LĐTBXH-TT năm 1995: 7 chỗ, TT 19-LĐTBXH/TT năm
  1990: 4 chỗ). Những văn bản này không có cạnh thay thế nào, nên cả bộ lọc lẫn đối chiếu cạnh đều
  không bắt được.
- **Cờ `validity_conflict` bật trên khoảng 43% chỗ**, chủ yếu vì BLLĐ 45/2019 mang cờ ("history từng
  ghi hết hiệu lực toàn bộ"). Cờ cấp văn bản trên chính văn bản trung tâm như vậy thì node `generate`
  không dùng để cảnh báo được, cần phân loại lý do mâu thuẫn trước khi dùng.

Hai điểm đã biết vẫn còn: nhóm 3 chọn sai thời điểm, rerank làm tệ nhóm 5 (R@5 0,43 so với 1,00 khi
không rerank). Thời gian `hybrid` trên CPU 32–86 s mỗi câu.

### Chạy lại sau khi loại văn bản đã bị thay thế (2026-10-07, chiều)

| | |
|---|---|
| Kết quả | `docs/results/retrieval/2026-10-07T1157-all.json` |
| Khác lượt 11:04 | bộ lọc mặc định loại 65 văn bản nguồn ghi còn hiệu lực nhưng đã bị văn bản đang có hiệu lực trong kho thay thế (cạnh mã 12, PR #44); payload nạp lại bằng `make index-payload`; cấu hình, bộ câu hỏi, cách tính giữ nguyên |

| Cấu hình | R@1 | R@3 | R@5 | R@8 | MRR | nDCG@5 |
|---|---|---|---|---|---|---|
| semantic | 0,43 (+0,04) | 0,60 (+0,04) | 0,75 (+0,07) | 0,80 (+0,01) | 0,60 (+0,04) | 0,62 (+0,06) |
| no-rerank | 0,46 (+0,01) | 0,65 (+0,04) | 0,73 (+0,04) | 0,76 (+0,02) | 0,64 (+0,02) | 0,64 (+0,03) |
| hybrid | 0,49 (0) | 0,65 (+0,06) | **0,76** (+0,02) | **0,85** (+0,02) | 0,67 (+0,01) | 0,66 (+0,02) |

Recall@5 theo nhóm, `hybrid`: nhóm 1 1,00; nhóm 2 0,90 (+0,10); nhóm 3 0,50; nhóm 5 0,43 (R@8 0,86,
+0,14). `semantic` nhóm 5 lên R@5 1,00 (+0,29), `no-rerank` nhóm 1 lên R@5 1,00.

So từng câu: 87/126 danh sách đổi, 27 nhãn đổi hạng và **cả 27 đều lên hạng**, không nhãn nào tụt.
Phần lớn là BLLĐ Điều 98, 113, 122, 130 lên 1–2 bậc khi NĐ 05/2015 và NĐ 27/2014 (đã bị NĐ 145/2020
thay thế) rời top 8. Nhóm 3 không đổi vì chạy `validity="all"`. Top 8 của các nhóm lọc mặc định không
còn chunk nào của văn bản bị thay thế.

Còn lại:

- **Văn bản cũ không có cạnh nào chiếm chỗ nhiều hơn**: chỗ của văn bản ban hành trước 2013 trong top 8
  `hybrid` tăng từ 36 lên 45/256, vì chỗ trống do văn bản bị thay thế để lại một phần rơi vào nhóm này
  (TT 7/LĐTBXH-TT năm 1995: 10 chỗ; TT 19-LĐTBXH/TT năm 1990: 5 chỗ). Không có cạnh để suy, phần này để
  `filter_validity`.
- **Bug đã sửa sau lượt này:** bản đầu của `superseded_by` gắn `superseded_by_doc_id` cho cả văn bản
  nguồn đã ghi hết hiệu lực (269 văn bản, 5.001 chunk thay vì 65 văn bản), kể cả Luật BHXH 41/2024
  "bị Luật Việc làm 2025 thay thế" là cạnh sai đã biết. Không làm đổi số đo vì các văn bản đó đã bị
  bộ lọc loại sẵn, nhưng sẽ làm tool `get_document_status` trả lời sai. Đã giới hạn về văn bản nguồn
  ghi còn sống.
- Rerank vẫn làm tệ nhóm 5 (R@5 0,43 so với 1,00 khi không rerank); nhóm 3 vẫn chọn sai thời điểm.
- **Ngưỡng fine-tune:** R@5 `hybrid` trên dev 0,75, `no-rerank` 0,88, `semantic` 0,88 (dev 12 câu).
  Vẫn giữ quyết định hoãn tune tới khi bộ kiểm thử đủ 150–200 câu.

### Chạy lại sau khi sửa hiệu lực cấp Điều (2026-10-07, 15:16)

| | |
|---|---|
| Kết quả | `docs/results/retrieval/2026-10-07T1516-all.json` |
| Khác lượt 11:57 | Điều/Khoản chỉ chết một Điểm hoặc mang mã chưa kiểm chứng (`HHL1P1/2/4`) giữ `expired_partial` (PR #49, deviation #33); bộ lọc không để hiệu lực cấp Điều làm sống lại văn bản hết hiệu lực toàn bộ (deviation #34). Payload nạp lại bằng `make index-payload`; cấu hình, bộ câu hỏi, cách tính giữ nguyên |

| Cấu hình | R@1 | R@3 | R@5 | R@8 | MRR | nDCG@5 |
|---|---|---|---|---|---|---|
| semantic | 0,43 | 0,60 | 0,75 | 0,80 | 0,60 | 0,62 |
| no-rerank | 0,46 | 0,65 | 0,73 | 0,76 | 0,64 | 0,64 |
| hybrid | 0,49 | 0,65 | 0,76 | 0,85 | 0,67 | 0,66 |

Không đổi so với lượt 11:57: cả 126 danh sách top 8 (42 câu × 3 cấu hình) giống hệt. 46 chunk trở lại
và 32 chunk bị loại thêm (8 văn bản hết hiệu lực toàn bộ, ví dụ NĐ 92/2009) không nằm trong top 8 của
câu nào. Bộ lọc mặc định trên snapshot 2026-10-01 giữ 18.534/32.731 chunk, Qdrant khớp vị từ Python.

### Chạy lại sau khi sửa metadata Luật BHXH 41/2024 (2026-10-09, 19:13)

| | |
|---|---|
| Kết quả | `docs/results/retrieval/2026-10-09T1913-all.json` |
| Thay đổi | Ngoại lệ validity cho doc `175027`: loại cạnh thay thế sai từ Luật 74/2025, bỏ các dòng Admin hết hiệu lực toàn văn, cập nhật payload Qdrant; giữ các sự kiện hiệu lực phạm vi Điều/Khoản |
| Cấu hình | Chạy `semantic,no-rerank`; bỏ `hybrid` vì rerank CPU trên 135 câu có thể kéo dài hàng giờ |

| Cấu hình | R@1 | R@3 | R@5 | R@8 | MRR | nDCG@5 |
|---|---:|---:|---:|---:|---:|---:|
| semantic | 0,45 | 0,63 | 0,75 | 0,85 | 0,66 | 0,64 |
| no-rerank | 0,51 | 0,70 | 0,77 | 0,81 | 0,71 | 0,70 |

Nhóm 5 (30 câu): semantic R@5 0,87; no-rerank R@5 0,88. q5-24 đến q5-29 lấy căn cứ hạng 1 ở
cả hai cấu hình; q5-23 lấy hai căn cứ ở hạng 3 (semantic) và 4 (no-rerank). Riêng q5-24 được
xác nhận bằng truy vấn trực tiếp `--validity in_force`: Điều 66 Luật 41/2024 xuất hiện hạng 1,
trạng thái `in_force`. Kết quả `hybrid` chưa chạy xong và không nằm trong báo cáo này.

## Bộ 160 câu, đủ ba cấu hình, rerank trên GPU (2026-10-14, 11:16)

| | |
|---|---|
| Kết quả | `docs/results/retrieval/2026-10-14T1116-all.json` |
| Bộ câu | 160 câu (PR #53), 135 câu có nhãn truy xuất (nhóm 1/2/3/5 = 40/30/35/30; 25 câu nhóm 4 không tính); dev 38, test 97 |
| Kho | snapshot 2026-10-01 sau PR #55 (Luật BHXH 41/2024 còn hiệu lực), payload nạp bằng `make process && make index-payload` |
| Reranker | TEI `86-1.8` trên Vast.ai RTX 3060 12 GB ($0,081/giờ), `RERANKER_BACKEND=tei`. `make rerank-check` KHỚP: chênh điểm lớn nhất 0,0010–0,0038, thứ tự 8 đầu trùng; TEI 0,7–1,0 s/câu so với 41–156 s trên CPU. Embedding câu hỏi và Qdrant vẫn chạy máy cá nhân |

| Cấu hình | R@1 | R@3 | R@5 | R@8 | MRR | nDCG@5 | s/câu |
|---|---:|---:|---:|---:|---:|---:|---:|
| semantic | 0,45 | 0,63 | 0,75 | 0,85 | 0,66 | 0,64 | 0,37 |
| no-rerank | 0,51 | 0,70 | 0,77 | 0,81 | 0,71 | 0,70 | 0,76 |
| hybrid | **0,55** | **0,71** | **0,79** | **0,87** | **0,76** | **0,72** | 1,50 |

`semantic` và `no-rerank` trùng số của lượt 2026-10-09 19:13 (cùng kho, cùng bộ câu), nên dữ liệu và
index trên hai máy khớp nhau.

Recall@5 theo nhóm:

| Nhóm | semantic | no-rerank | hybrid |
|---|---:|---:|---:|
| 1 (40) | 0,90 | 0,95 | **0,98** |
| 2 (30) | 0,70 | 0,70 | **0,82** |
| 3 (35) | 0,53 | 0,53 | **0,67** |
| 5 (30) | 0,87 | **0,88** | 0,63 |
| dev (38) | 0,72 | **0,81** | 0,76 |
| test (97) | 0,77 | 0,75 | **0,80** |

Nhận xét:

- Rerank giúp nhóm 2 (+0,12) và nhóm 3 (+0,14 R@5, MRR 0,40 → 0,67) nhưng vẫn làm tệ nhóm 5:
  R@5 0,88 → 0,63, dù R@8 còn 0,90. Căn cứ của câu tính toán bị đẩy xuống hạng 6–8, không mất hẳn.
  Chỉ 2 câu rerank đẩy hết nhãn khỏi top 8 (q5-07, q3-18).
- 7/135 câu trượt ở cả ba cấu hình: q3-03, q3-05, q3-07, q3-08 (lương tối thiểu vùng theo thời
  điểm, nhãn là Điều 3 của NĐ 90/2019, 38/2022, 74/2024, 293/2025, truy xuất ra nghị định khác thời
  điểm), q3-09, q3-30 (điều kiện hưởng lương hưu theo mốc 01/07/2025) và q1-39 (tuổi lao động, nhãn
  BLLĐ Điều 3 Khoản 1, truy xuất ra Điều 143/145 về lao động chưa thành niên). Nhóm 3 cần chọn
  văn bản theo `as_of`, việc của `filter_validity`.
- **Ngưỡng fine-tune** (`docs/fine-tune-embedding.md`, R@5 < 0,85): hybrid toàn bộ 0,79, dev 0,76;
  `no-rerank` dev 0,81. Dưới ngưỡng, nhưng phần thiếu tập trung ở nhóm 3 (thời điểm) và nhóm 5
  (rerank), không phải lỗi embedding; nên tune `RERANK_KEEP`/RRF và thử bỏ rerank cho câu tính
  toán trên dev trước khi tính tới fine-tune.

## Tinh chỉnh top_k, rrf_k, có/không rerank trên dev (2026-10-14, 12:54)

| | |
|---|---|
| Kết quả | `docs/results/retrieval/2026-10-14T1254-tune.json` (độ đo của cả 32 cấu hình, kết quả từng câu của cấu hình được chọn và cấu hình mặc định) |
| Lệnh | `RERANKER_BACKEND=tei RERANKER_URL=... make eval-tune`; TEI `86-1.8` trên Vast.ai RTX 3060 ($0,068/giờ), `rerank-check` KHỚP (chênh 0,0038) |
| Lưới | `top_k` 10/20/30/40 × `rrf_k` 10/30/60/100 × có/không rerank; `RERANK_KEEP` = 8 |
| Chọn | R@5 trên dev cao nhất, hòa thì MRR dev; dev 38 câu, test 97 câu, cùng kho và bộ câu với lượt 11:16 |
| Cache | 8.655 cặp (câu hỏi, chunk) chấm một lần, lưu `data/processed/rerank_scores.json`; chạy lại bằng `make eval-tune ARGS=--cache-only` không cần GPU |

Đại diện mỗi nhóm cấu hình (`rrf_k` gần như không đổi kết quả, xem dưới):

| Cấu hình | dev R@5 | dev MRR | dev R@8 | test R@5 | test MRR |
|---|---:|---:|---:|---:|---:|
| top20-rrf60-norerank (**chọn theo dev**) | **0,811** | 0,796 | 0,864 | 0,754 | 0,678 |
| top10-rrf60-norerank | 0,798 | 0,784 | 0,851 | 0,780 | 0,695 |
| top10-rrf60-rerank | 0,785 | **0,841** | **0,890** | **0,826** | **0,734** |
| top20-rrf60-rerank (mặc định hiện tại) | 0,759 | 0,836 | 0,890 | 0,796 | 0,726 |
| top30-rrf60-rerank | 0,746 | 0,835 | 0,890 | 0,790 | 0,720 |
| top40-rrf60-rerank | 0,746 | 0,827 | 0,838 | 0,790 | 0,727 |

Nhận xét:

- **Dev và test chọn ngược nhau.** Theo khóa đã đặt trước (R@5 dev), cấu hình được chọn là bỏ rerank,
  `top_k` 20. Nhưng trên test cấu hình đó kém nhất nhóm (R@5 0,754), còn `top10 + rerank` tốt nhất cả
  lưới (R@5 0,826, MRR 0,734). Trên dev, khoảng cách R@5 0,811 với 0,785 chỉ là khoảng 1 nhãn trong
  38 câu, trong khi rerank thắng rõ ở MRR dev (0,841 so với 0,796) và R@8 dev (0,890 so với 0,864).
  Dev 38 câu quá nhỏ để R@5 một mình phân định.
- **Quyết định (2026-10-14, người dùng chốt):** dùng `top10-rrf60-rerank`, đổi `retrieval_top_k`
  mặc định 20 → 10, giữ rerank và `rrf_k` 60. Cấu hình này thắng MRR dev và R@8 dev, thua R@5 dev
  khoảng 1 nhãn. Vì quyết định được đưa ra **sau khi đã thấy số test của mọi cấu hình**, số test
  0,826 / 0,734 không còn là số đo mù; báo cáo phải ghi rõ điều này (deviation #35). Lượt tune sau
  nên đặt khóa chọn bằng nDCG@5 hoặc MRR trên dev từ trước, và chỉ xem số test của cấu hình đã chọn.
- **Mức cải thiện so với mặc định cũ** (`top20-rrf60-rerank` → `top10-rrf60-rerank`, cùng 135 câu):

  | Phần | R@1 | R@5 | R@8 | MRR |
  |---|---:|---:|---:|---:|
  | tất cả (135) | 0,554 → 0,554 | **0,785 → 0,815** | 0,867 → 0,885 | 0,757 → 0,764 |
  | nhóm 1 (40) | 0,800 → 0,800 | 0,975 → 0,975 | 0,975 → 0,975 | 0,869 → 0,871 |
  | nhóm 2 (30) | 0,361 → 0,361 | 0,817 → 0,817 | 0,867 → 0,850 | 0,828 → 0,828 |
  | nhóm 3 (35) | 0,543 → 0,543 | 0,671 → 0,686 | 0,714 → 0,771 | 0,671 → 0,682 |
  | nhóm 5 (30) | 0,433 → 0,433 | **0,633 → 0,750** | 0,900 → 0,933 | 0,638 → 0,654 |

  Phần tăng gần như chỉ đến từ nhóm 5: bớt ứng viên thì bớt văn bản cũ và văn bản hướng dẫn chen
  lên trên Điều luật gốc. R@1 không đổi ở mọi nhóm, tức tune chỉ kéo nhãn từ hạng 6–8 vào top 5, không
  làm kết quả đứng đầu tốt hơn. Nhóm 2 mất khoảng 1 nhãn ở R@8 vì câu nhiều bước đôi khi cần ứng viên
  xa hơn hạng 10. Số cặp đưa vào rerank giảm khoảng một nửa nên rerank nhanh hơn. Phần thiếu còn lại
  không nằm ở tham số: nhóm 3 cần `filter_validity` chọn văn bản theo thời điểm, nhóm 5 cần xem lại nhãn
  (vd NĐ 145/2020 Điều 55 cho câu làm thêm giờ, lượt 11:16).
- **Rerank: ít ứng viên tốt hơn nhiều ứng viên.** Có rerank, `top_k` 10 hơn 20/30/40 ở cả dev và test.
  Khớp phân tích lượt 11:16: ứng viên càng nhiều thì càng có thêm văn bản cũ mang hiệu lực sai từ nguồn
  và văn bản hướng dẫn chi tiết, reranker hay đẩy chúng lên trên nhãn.
- **`rrf_k` không có tác dụng.** Có rerank thì tập ứng viên chỉ phụ thuộc `top_k` nên `rrf_k` không đổi
  gì, đúng như thiết kế. Không rerank thì `rrf_k` chỉ đổi thứ tự vài chunk hòa điểm (chênh ≤ 0,013).
  Giữ 60.

## Đo bước mở rộng viết tắt trên 12 biến thể dev (deviation #37)

**Khóa chọn, đặt trước khi chạy (2026-10-23):**

- **Câu đo:** 12 câu biến thể viết tắt của câu dev (cột `bien_the_cua`), nhãn chép
  từ câu gốc: nhóm 1 (4), nhóm 2 (4), nhóm 3 (2), nhóm 5 (2). Chạy bằng `--only-variants --split dev`.
- **Cấu hình:** `hybrid` (dense + sparse + RRF + rerank, `top_k` 10, `keep` 8), rerank trên CPU. Hai lượt
  chỉ khác `--no-abbrev`: có và không mở rộng viết tắt.
- **Chỉ số chính:** MRR trên 12 câu. Phụ: Recall@5, Recall@8, nDCG@5. Không xem số theo từng câu để đổi cấu
  hình, và không chọn lại câu hay nhãn sau khi thấy kết quả.
- **Cách đọc:** chỉ so hai lượt với nhau. 12 câu quá ít để kết luận có ý nghĩa thống kê, nên báo cáo kết quả
  như chiều hướng, ghi rõ số câu mỗi bên hơn và kém. MRR có mở rộng cao hơn thì giữ bước này, bằng nhau
  hoặc thấp hơn thì ghi nhận vào deviation #37 để người dùng quyết định giữ hay bỏ.
- **Index:** ghi rõ bản index trong Qdrant lúc đo (v8 sau `make index-pull`).

**Đổi id sau khi đo (24/10, theo review PR #89):** biến thể giờ có id dạng `qX-YYv` và cột
`bien_the_cua`. Hai file kết quả JSON và phần mô tả bên dưới ghi **id cũ chọn tay**: q1-42 là q1-16v,
q1-49 là q1-28v, q1-56 là q1-30v, q1-68 là q1-36v, q2-31 là q2-20v, q2-36 là q2-21v, q2-38 là
q2-18v, q2-41 là q2-14v, q3-36 là q3-10v, q3-38 là q3-06v, q5-33 là q5-28v, q5-35 là q5-21v.

**Đổi nhãn sau khi đo (25/10, PR #88):** q5-28v chép nhãn mới của q5-28, thêm
`158/2025/NĐ-CP Điều 13 Khoản 1`. Hai file kết quả JSON chấm câu này (q5-33) theo nhãn cũ chỉ có Luật,
nên số của nó không so trực tiếp được với lượt đo sau; so sánh có/không mở rộng bên dưới vẫn đúng vì hai
lượt dùng cùng nhãn.

**Kết quả (2026-10-23, 14:37 và 14:42):** index `2026-10-01-v8` (Qdrant 1.19.2, 32.731 point, client 1.19.1),
`top_k` 10, `keep` 8, rerank bge-reranker-v2-m3 trên CPU. File: `docs/results/retrieval/2026-10-23T1437-dev-variants.json`
(có mở rộng) và `2026-10-23T1442-dev-variants-noabbrev.json` (không mở rộng).

| 12 biến thể dev | R@1 | R@3 | R@5 | R@8 | MRR | nDCG@5 |
|---|---:|---:|---:|---:|---:|---:|
| có mở rộng viết tắt | 0,708 | 0,792 | 0,833 | 0,833 | **0,875** | 0,809 |
| không mở rộng | 0,708 | 0,708 | 0,708 | 0,708 | 0,750 | 0,718 |

| Nhóm (số câu) | MRR có | MRR không |
|---|---:|---:|
| 1 (4) | 0,875 | 1,000 |
| 2 (4) | 0,750 | 0,250 |
| 3 (2) | 1,000 | 1,000 |
| 5 (2) | 1,000 | 1,000 |

- **Theo khóa chọn đã đặt trước (MRR), có mở rộng hơn: 0,875 so với 0,750.** Hai lượt tất định, cùng index.
- **Mức hơn đến từ 3 câu đổi hạng trên 12:** 2 tốt hơn, 1 kém hơn, 9 bằng nhau.
  - Tốt hơn: q2-31 và q2-38, cùng chứa "TCTV". Không mở rộng thì không câu nào tìm thấy nhãn; có mở rộng thì
    nhãn đứng hạng 1.
  - Kém hơn: q1-49 (nhãn từ hạng 1 xuống hạng 2).
  - q2-36 (có BHTN và TCTV) trượt cả hai lượt; nhóm 2 vẫn yếu với câu viết tắt (R@5 0,500 dù có mở rộng).
  - Nhóm 1, 3, 5 gần như không đổi, nên bước này không làm hại chung.
- **Giới hạn:** 12 câu, 3 câu đổi hạng, nên đây là chiều hướng ủng hộ giữ bước mở rộng, chưa đủ để kết luận có ý
  nghĩa thống kê. Biến thể dev chép nhãn từ câu gốc dev nên không dùng để báo cáo số cuối; số cuối vẫn lấy trên test.

## Graph agentic chạy thật lần đầu, 45 câu dev (2026-10-23, issue #78)

**Cấu hình đo:** Qwen3-14B-AWQ qua vLLM 0.11.0 trên RTX 3090 thuê (Vast.ai, image chung không có sẵn
vLLM, phải cài tay và ghim `transformers<5`, xem `docs/notes/vllm-on-gpu.md`), `max-model-len` 16384,
tool calling parser hermes, prefix caching bật. Embedding BGE-M3 và reranker chạy CPU máy cá nhân,
qua tunnel SSH tới vLLM. `HITL_ENABLED=false`. Index Qdrant v8 (32.731 point), kho đã `make process`
theo đúng code `main` (chunk 32.731, văn bản bị thay thế 126, quan hệ đọc từ câu chữ 546, cảnh báo
hiệu lực 223). Lệnh: `make agent-dev ARGS="--limit 0"` → `docs/results/baseline/agent-dev-20261023-160420.jsonl`.

### So với mục tiêu issue #78 và bản cơ sở (`dev-20261022-141447.jsonl`)

| Mục tiêu | Kết quả |
|---|---|
| Route đúng gần 45/45 | **Đạt**: 45/45 |
| Hai câu `refuse` ra `refused` | **Đạt**: 2/2 |
| Nhóm 3: `as_of` đúng 6/6 | **Đạt**: 6/6 |
| Nhóm 3 trúng nhiều hơn 3/6 | **Đạt**: 4/6 |
| Nhóm 4 ít câu `answered` hơn bản cơ sở (4/5) | **Đạt**: 0/5 (4 `clarify`, 1 `no_basis`) |
| Các nhóm khác không tụt | **Chưa đạt**: tổng trúng nhãn 31/38 (bản cơ sở 34/38; 38 là số câu có nhãn, 5 câu nhóm 4 không có nhãn nên không tính); nhóm 1 12/12→12/12, nhóm 2 13/13→10/13, nhóm 3 3/6→4/6, nhóm 5 6/7→5/7 |

Precision/recall trích dẫn (`make eval-citations`): tổng P 0,820 R 0,600 (bản cơ sở P 0,672 R 0,636);
nhóm 1 P 0,700 R 1,000; nhóm 2 P 0,850 R 0,444; nhóm 3 P 1,000 R 0,500; nhóm 5 P 1,000 R 0,625; số
đúng nhóm 5 4/7 (0,571). Bản cơ sở chấm bằng cùng parser mới cũng ra 4/7 (q5-02, q5-08, q5-21,
q5-28), nên về số đúng agent và bản cơ sở **hòa**: agent được thêm q5-01, mất q5-28. Độ trễ p50 47,4 s, p95 119,9 s, lớn nhất 137,7 s (rerank
CPU chiếm phần lớn).

Bảy câu tụt nhãn so với bản cơ sở, chia hai loại nguyên nhân:

- **Vòng lặp không hội tụ (5 câu):** q2-21, q3-18, q3-22, q5-28, q5-30 dùng hết 12 lượt tool rồi ra
  `clarify`/`no_basis` thay vì trả lời như bản cơ sở. Soát `tool_trace` thì q3-18, q3-22, q5-28 hết
  lượt vì tool trả rỗng do filter sai giá trị hoặc gọi lặp `get_document_status` (xem mục ngân sách
  bên dưới), không phải vì câu khó.
- **Lỗi chọn trích dẫn của `generate` (2 câu):** q2-05 và q2-18 chỉ dùng 3–4 lượt tool,
  `retrieval_eval = correct`, kết quả `answered`, ngữ cảnh đã có đoạn đúng nhưng câu trả lời trích
  sai. q2-05 có Điều 98 BLLĐ và Điều 56 NĐ 145 trong ngữ cảnh mà trích Điều 57 (làm thêm ban đêm);
  q2-18 có Điều 46 BLLĐ mà trích Điều 12 TT 10/2020. Hai câu này không do vòng lặp.

### Ngân sách tool 4/3/12 so với p95 đo được

Lượt tool/câu: trung bình 5,6; p50 4; **p90 = p95 = 12 (bằng trần)**; 10/43 câu dùng hết 12 lượt.
Trong 10 câu chạm trần chỉ **2 trúng nhãn** (6 `clarify`, 2 `no_basis`); 33 câu dưới 12 lượt thì
**29 trúng nhãn (88%)**.

Hai loại "trần" cần phân biệt:

| Nhóm | Dùng hết 12 lượt (`tool_call_count >= 12`) | Bị cắt ở 4 lượt/lần chạy (`truncated`) |
|---|---:|---:|
| 1 | 0 | 5 |
| 2 | 1 | 6 |
| 3 | 4 | 5 |
| 4 | 3 | 3 |
| 5 | 2 | 2 |
| Tổng | **10** | **21** |

Con số "5/12, 6/13, 5/6, 3/5, 2/7" ghi trước đây là số câu `truncated`, không phải số câu chạm trần
12 lượt. Số vòng truy xuất ngoài: 1 vòng 29 câu, 2 vòng 8 câu, 3 vòng 6 câu (trần 3 vòng theo config,
không câu nào vượt).

**Nguyên nhân chạm trần (soát `tool_trace`, theo review PR #91):** tool trả rỗng vì filter sai giá
trị, mô hình thấy rỗng thì đổi cách gọi cho tới hết ngân sách.

- q3-18: `doc_types: ["law","decree","circular"]` rồi `["nghidinh","thongtu"]` → toàn "0 đoạn", trong
  khi payload lưu `doc_type` là "Luật", "Nghị định", "Thông tư". Khoảng 9/12 lượt trả rỗng.
- q5-28: 4 lượt đầu `domain: "social_insurance"` → 0 đoạn; cả kho chỉ có `domain = "labor"`
  (32.731/32.731 chunk).
- q3-22: 10/12 lượt là `get_document_status`, có 2 lượt lỗi `validity`.

`RetrievalFilters.doc_types: list[str]` và `domain: str` nhận chuỗi bất kỳ nên giá trị sai không báo
lỗi mà lặng lẽ trả rỗng. Sửa bằng `Literal` ở PR riêng `fix/tool-filter-values` (xem TODO GĐ 4).

**Kết luận (đã sửa so với bản đầu): chạm trần 12 lượt do tool trả rỗng vì filter sai giá trị và gọi
lặp, không phải do câu khó/mơ hồ.** Vẫn giữ nguyên 4/3/12 vì tăng ngân sách không sửa được nguyên
nhân (mô hình tiếp tục gọi sai), nhưng lý do là nguyên nhân nằm ở tool chứ không ở ngân sách.

### Ngưỡng `grade_skip_high`/`grade_skip_low` (0,95 / 0,05, deviation #45)

14/43 câu bỏ qua LLM chấm (điểm rerank cao nhất ≥ 0,95): 12/14 trúng nhãn, cả 14 đều `answered`.
Điểm rerank cao nhất của câu trúng nhãn thấp nhất là 0,72. Nhóm 4 (không có căn cứ) không câu nào
lọt vùng bỏ qua, nhưng hai câu gần ngưỡng: q4-05 0,913, q4-08 0,782. `grade_skip_low` 0,05 chưa lần
nào kích hoạt (câu thấp nhất của nhóm 4 là 0,058 và 0,116). **Giữ nguyên 0,95/0,05.**

### Bug tìm thấy và đã sửa: mô hình không gọi tool thật (deviation #52)

Prompt `agent_retrieve.md` viết ví dụ theo chữ `Action: search_legal {...}` (đúng định dạng bài
ReAct gốc). Qwen3-14B-AWQ bắt chước định dạng chữ đó, viết `Action: ...` vào nội dung trả lời thay vì
gọi hàm thật; `tool_calls` rỗng nên node tưởng mô hình không gọi tool và tự chạy `search_legal` thay.
Kiểm trên 5 câu trước khi sửa: **0/5 câu gọi tool thật.** Sửa prompt: yêu cầu luôn dùng function
calling, cấm viết `Action:` thành chữ, đổi mọi ví dụ sang dạng mô tả "gọi `tool` với tham số …". Sau
sửa: **5/5 câu gọi tool thật**, không đổi route hay nhãn trúng. Thêm test
`tests/agent/test_agent_retrieve_prompt.py` chặn ví dụ dạng `Action:`/`Thought:` quay lại. Kết quả
45 câu chính thức ở trên đo trên bản đã sửa lỗi này (chưa có quy tắc "dừng sớm" bên dưới).

### Bug tìm thấy, chưa sửa (ghi lại để làm tiếp)

- **Tham số và giá trị filter của tool** (nguyên nhân chính của các câu chạm trần, xem mục ngân
  sách): 4 lượt gọi sai tham số (`LỖI:` trong `tool_trace`): `keyword_search` gửi `filters.top_k`
  không có trong schema (q3-18), `get_document_status` gửi `validity` không có trong schema (q3-22,
  2 lượt), `check_source` gọi trước `get_document` (q4-05); cùng với `doc_types`/`domain` nhận giá
  trị lạ. Hướng sửa đã chốt ở review: `doc_types` dùng `Literal` lấy từ `chunks.jsonl`, bỏ `domain`
  khỏi schema mà mô hình thấy (kho chỉ có `labor`), giá trị lạ thì tool trả lỗi để mô hình sửa; làm
  ở PR `fix/tool-filter-values`.
- **`clarify_question` lặp lại nguyên văn ví dụ trong prompt, không theo câu hỏi thật.** Bốn câu
  nhóm 4 hoàn toàn khác chủ đề (miễn thuế TNCN, xóa dữ liệu cá nhân, xử lý thông tin sai trên
  website, chuyển dữ liệu ra nước ngoài) đều nhận đúng một câu hỏi lại: "Bạn có thể nói rõ thêm tình
  huống của mình không (loại hợp đồng, ai chấm dứt hợp đồng, thời điểm xảy ra)...". Cụm "(loại hợp
  đồng, thời điểm, vùng lương, ai chấm dứt hợp đồng)" là ví dụ minh họa "ambiguous" trong
  `prompts/grade_context.md` dòng 12; mô hình chép lại cụm này thay vì đọc ngữ cảnh thật đã lấy
  (ngữ cảnh của 4 câu này đều lạc đề, đúng vì kho không có căn cứ — nhóm 4 `has_basis=false`). **Đã chốt
  ở review:** sửa `grade_context.md` bằng 2–3 ví dụ khác chủ đề và thêm câu "câu hỏi lại phải nêu đúng
  chi tiết còn thiếu của câu hỏi này, không chép ví dụ"; làm ở PR riêng.
- ~~`citation_eval.number_correct` chưa hiểu số viết bằng chữ ("28 triệu đồng")~~ **Đã sửa** ở commit
  `fix(eval): parse Vietnamese number words in citation_eval`: `numbers_in` hiểu "nghìn/ngàn",
  "triệu", "tỷ/tỉ" đứng ngay sau số ("28 triệu" = 28.000.000, "1,5 triệu" = 1.500.000). Trước khi
  sửa bảng tự động báo nhóm 5 đúng 3/7 vì q5-21 bị đếm sai; sau khi sửa chạy lại trên cùng jsonl cho
  **4/7** (q5-01 150.000, q5-02 200.000, q5-08 270.000, q5-21 28 triệu), khớp với đọc tay. Ba câu còn
  lại: q5-10 sai thật (180.000 thay vì 360.000, tính nhầm công thức/biến), q5-28 và q5-30 ra `clarify`
  nên không có số. Chưa gộp được dạng ghép "1 triệu 500 nghìn" (đọc thành hai số rời).

### Multi-hop đến Thông tư

Không câu nào trong 45 câu dev có nhãn là Thông tư, nên hop thứ hai (Nghị định → Thông tư) chưa có
bằng chứng trên dữ liệu thật, chỉ có test offline (`test_multi_hop_luat_sang_nghi_dinh_huong_dan`,
dừng ở Nghị định). `get_related_documents` được gọi ở 23/43 câu (53%), đôi khi không cần thiết (ví
dụ các câu nhóm 4 ở trên). Cần thêm câu hỏi dev/test có nhãn Thông tư để đo được — việc của người
viết bộ câu hỏi.

### Thử quy tắc "dừng sớm" (mẫu nhỏ, chưa phải số chính thức)

Thêm một quy tắc vào `agent_retrieve.md`: đủ ý thì trả lời "XONG" ngay, không gọi thêm
`get_related_documents`/`get_document_status`/`get_document` "cho chắc" nếu câu hỏi không hỏi về
hiệu lực, thay thế hay văn bản hướng dẫn. Chạy lại 13 câu (7 câu tụt nhãn ở trên + vài câu dễ từng
chạm trần); tunnel SSH rớt giữa chừng nên chỉ 11/13 câu có kết quả:

| Chỉ số (11 câu) | Trước | Sau |
|---|---:|---:|
| Chạm trần ngân sách | 7 | 4 |
| Lượt tool trung bình/câu | 6,5 | 6,2 |
| Trúng nhãn | 5 | 6 |
| Giây/câu trung bình | 63 | 57 |

Không câu nào đang đúng bị tụt; q2-18 từ không trúng nhãn thành trúng. Bốn câu khó nhất (q4-05,
q2-21, q3-18, q3-22) vẫn dùng đủ 12 lượt và không đổi outcome — quy tắc này không đủ cho các câu mơ
hồ thật sự, cần xem lại `grade_context`/`expand_or_rewrite`. **Quy tắc này đã gỡ khỏi `main`** (prompt
hiện tại khớp đúng với kết quả 45 câu chính thức ở trên) vì chưa đo đủ 45 câu.

**Nguyên văn quy tắc** (thêm vào `src/lawrag/agent/prompts/agent_retrieve.md`, ngay sau mục "Tên hoặc
số hiệu khớp nhiều văn bản"), để buổi GPU sau chạy lại đúng bản này:

```text
- Dừng sớm: khi các đoạn đã lấy được trả lời đủ ý của VIỆC CẦN TRA thì trả lời đúng một chữ "XONG".
  Không gọi thêm `get_related_documents`, `get_document_status` hay `get_document` "cho chắc" nếu
  câu hỏi không hỏi về hiệu lực, thay thế, văn bản hướng dẫn hay một Điều đã biết số.
```

**Kế hoạch đo lại (chốt ở review PR #91, khóa chọn ghi trước khi chạy):** sau khi sửa filter của tool
đã merge, chạy hai lượt trên đủ 45 câu dev, cùng một backend reranker (kiểm `config.reranker_backend`
trong jsonl): (A) chỉ sửa filter, (B) sửa filter + dừng sớm. Chỉ số chính là **số câu trúng nhãn**
(trên 38 câu có nhãn); phụ là số lượt tool trung bình và số câu dùng hết 12 lượt. Chạy dừng sớm khi
chưa sửa filter thì không tách được tác dụng của từng thay đổi. Lượt A cũng là số mới để so với bản
cơ sở.

### Chi phí và thời gian

Buổi khoảng 2 giờ (tạo máy, cài tay vLLM vì image không có sẵn ~15 phút, chạy 45 câu ~43 phút, thử
quy tắc dừng sớm ~13 phút, phần còn lại là soát lỗi mạng/tunnel). Giá ước tính theo buổi trước
(~0,27 USD/giờ RTX 3090 Vast.ai); không có số dư credit hay `$/hr` chính xác của buổi này vì không
truy cập được trang Billing. Máy đã Destroy ngay sau khi tunnel không nối lại được.

## Graph agentic sau khi sửa filter: ba lượt A, B, C trên 45 câu dev (2026-10-25, issue #78)

**Cấu hình:** Qwen3-14B-AWQ qua vLLM 0.11.0 (`--gpu-memory-utilization 0.80`) và reranker
`BAAI/bge-reranker-v2-m3` qua `vllm serve --task score` (`0.08`) **chung một card** RTX 3090 (Vast.ai),
`RERANKER_BACKEND=vllm` (#95). vLLM tự áp tham số lấy mẫu của mô hình (`temperature 0,6, top_k 20,
top_p 0,95`). `HITL_ENABLED=false`, index v8. Mã nguồn là `main` có #91 và #93; lượt A, B, C chạy thêm
bản sửa "Luật"/"Bộ luật" (PR riêng, xem mục bug dưới). Chạy trên bản 45 câu dev gốc (38 câu có nhãn),
không phải `questions.jsonl` hiện tại (đã thêm câu mới), để cùng mẫu số với bản cơ sở và lượt 23/10:
`make agent-dev ARGS="--file <45 câu gốc> --limit 0"`.

Ba lượt chỉ khác nhau đúng một thay đổi so với A:

| Lượt | Thay đổi so với A | File kết quả |
|---|---|---|
| A | không | `agent-dev-20261025-161705.jsonl` |
| B | thêm quy tắc "dừng sớm" (nguyên văn ở mục "Thử quy tắc dừng sớm" trên) | `agent-dev-20261025-163320.jsonl` |
| C | thêm ví dụ `grade_context` mới của PR #94 | `agent-dev-20261025-165517.jsonl` |

### Trúng nhãn (38 câu có nhãn)

| Nhóm | Bản cơ sở | Agent 23/10 | **A** | **B** (dừng sớm) | **C** (#94) |
|---|---:|---:|---:|---:|---:|
| 1 (12 câu) | 12 | 12 | 12 | 12 | 12 |
| 2 (13 câu) | 13 | 10 | 12 | 13 | 13 |
| 3 (6 câu) | 3 | 4 | 4 | 4 | 4 |
| 5 (7 câu) | 6 | 5 | 4 | 5 | 4 |
| **Tổng (38)** | **34** | 31 | **32** | **34** | **33** |

Tiêu chí của #78: route đúng 45/45, `refused` 2/2, nhóm 3 `as_of` đúng 6/6 và trúng 4/6 (hơn 3/6),
nhóm 4 không câu nào `answered` (4 `clarify`, 1 `no_basis`, 2 `refused`) và không câu nhóm 4 nào lọt
vùng bỏ qua LLM với kết quả `correct`: **đạt ở cả A, B, C**. Tiêu chí "các nhóm khác không tụt so với
bản cơ sở" (34/38): A 32 và C 33 chưa đạt, **B 34 đạt**. Câu đổi kết quả so với A: B cứu q2-05 và q5-01,
C cứu q2-05, không câu nào tụt.

### Chỉ số phụ, trích dẫn, tốc độ

| | Bản cơ sở | Agent 23/10 | A | B | C |
|---|---:|---:|---:|---:|---:|
| Lượt tool trung bình (43 câu truy xuất) | | 5,6 | 5,0 | 4,7 | 4,8 |
| Câu dùng hết 12 lượt | | 10 | 8 | 9 | 7 |
| Câu mô hình không gọi tool (cảnh báo) | | 0 | 12 | 9 | 12 |
| Lượt tool báo `LỖI:` | | 4 | 12 | 19 | 16 |
| Outcome `clarify` | | 8 | 8 | 8 | 5 |
| Trích dẫn P / R (tổng) | 0,672 / 0,636 | 0,820 / 0,600 | 0,955 / 0,550 | 0,957 / 0,583 | 0,957 / 0,567 |
| Số đúng nhóm 5 (7 câu) | 4 | 4 | 3 | 5 | 3 |
| Độ trễ p50 / p95 (s) | | 47,4 / 119,9 | **17,3 / 42,0** | 16,1 / 39,1 | 18,5 / 46,9 |
| Nhóm 2 tách từ 2 câu con | | 3/13 | 2/13 | 2/13 | 2/13 |

Mỗi lượt 45 câu mất khoảng 16–18 phút (23/10: 43 phút), nhờ rerank chạy trên GPU thay vì CPU.

**Số "câu hết 12 lượt" và "LỖI" lấy theo `tool_call_count >= 12` và `summary` bắt đầu bằng `LỖI:`.**
Phần lớn lượt `LỖI:` là `filters.top_k` (mô hình nhét `top_k` vào `filters`): 36/47 lượt `LỖI:` của cả ba lượt
(soát lại 26/10). Tool trả lỗi kèm danh sách trường hợp lệ và mô hình sửa ở lượt sau, nhưng mỗi lượt lỗi vẫn trừ
ngân sách (4 mỗi lần chạy, 12 mỗi câu), nên đây là một lý do khiến nhiều câu chạm trần. #99 sửa bằng
`toolbox.repair_args`: chuyển `filters.top_k` ra ngoài trước khi kiểm tham số.

### Reranker `vllm` chung card với vLLM

`RERANKER_BACKEND=vllm make rerank-check` **KHỚP** trên cả 3 câu mẫu: chênh điểm lớn nhất 0,0003–0,0004
(ngưỡng 0,01), thứ tự 8 chunk đầu trùng, thang điểm trong [0, 1]. Thời gian chấm 15–17 ứng viên: 0,5–0,7 s
bằng vLLM so với 13–19 s bằng CPU. Cờ `--task score` được chấp nhận ở vLLM 0.11.0 và 0,08 VRAM đủ (không OOM).
Cả ba lượt dùng backend này (`config.reranker_backend` trong jsonl là `vllm`).

### Bug tìm thấy ở buổi này

- **Lọc loại văn bản "Luật" làm mất Bộ luật Lao động** (đã sửa ở PR riêng). Mô hình chọn
  `doc_types: ["Luật"]` cho `45/2019/QH14`, mà kho phân loại nó là "Bộ luật" (hai loại riêng: "Luật" 2.082
  chunk, "Bộ luật" 1.260 chunk) nên bộ lọc loại mất chính văn bản đó. Chạy thử 3 câu trước lượt A: q1-06 trả 0
  đoạn ở hai lượt, hết 12 lượt rồi `no_basis`; q1-02 không có BLLĐ trong ngữ cảnh và trích sai Nghị định 283/2026
  (cả hai trúng nhãn ở lượt 23/10). Sau khi sửa (tool lọc cả "Bộ luật" khi mô hình chọn "Luật"): 3/3 trúng,
  1,3 lượt tool mỗi câu.
- **Mô hình không gọi tool ở 9–12 câu** (node tự chạy `search_legal` thay; lượt 23/10 là 0). Đa số vẫn trúng
  nhờ bước dự phòng (8 trên 12 ở lượt A). Lặp đúng các câu q1-01, q1-09, q2-13, q2-14, q2-16, q2-18… ở cả ba lượt,
  đều ở vòng 0, nên không phải ngẫu nhiên. Chưa rõ nguyên nhân (mô hình trả lời luôn, hay parser hermes không đọc
  được lời gọi). #99 ghi 300 ký tự đầu câu trả lời của mô hình vào cảnh báo và đọc khối `<tool_call>` nằm trong
  phần chữ; nguyên nhân xem ở buổi đo lại.
- **Bốn câu trượt ở cả ba lượt** (q3-18, q3-22, q5-28, q5-30), nguyên nhân khác nhau:
  - q5-28: mô hình lọc `doc_nums` bằng số hiệu nó đoán theo trí nhớ (`58/2014/QH13`, `152/2006/QH11`,
    `115/2020/NĐ-CP`, `14/2014/QH13`), không có trong kho hoặc đã hết hiệu lực nên mọi lượt trả 0 đoạn, hết 12 lượt
    rồi hỏi lại. Đây là lỗi kiểu `doc_types` cũ nhưng ở trường `doc_nums`: số hiệu lạ vẫn lặng lẽ trả rỗng. #99:
    lọc có chỉ định văn bản mà ra 0 đoạn thì tool tìm lại một lần không có phần đó (deviation #56).
  - q3-18, q3-22: `get_document_status` và `get_related_documents` lặp lại trên cùng văn bản, không đem về đoạn
    nào (q3-22: 11 trên 12 lượt, đổi dần `clause_number` tới `"0"`), hết ngân sách rồi hỏi lại. #99: luật dừng sớm
    trong code, 2 lượt tool liền không có đoạn mới thì kết thúc lần chạy (deviation #55). Ở lượt C, q3-22 còn bị
    loại 6 trích dẫn vì `quote` chép nhãn hiệu lực ("văn bản đã hết hiệu lực"). q3-18 còn một nguyên nhân chưa có
    bản sửa: tìm kiếm không đem về NĐ 95/2013, nên lọc theo ngày 14/04/2020 ra rỗng.
  - q5-30, và q5-01 ở lượt A, C: truy xuất đúng (nhãn nằm trong ngữ cảnh, chỉ 3–4 lượt tool) nhưng trích dẫn duy nhất
    bị loại nên câu trả lời thành `no_basis`. **Soát lại 26/10: `verify_citations` không loại nhầm**; `passage_id`
    đúng nhưng `quote` do mô hình bịa. q5-01 chép nguyên quote của ví dụ few-shot Điều 98 trong `generate.md`
    ("Vào ngày thường, ít nhất bằng 150%") vào đoạn Khoản 1 Điều 55 NĐ 145/2020, đoạn không có câu này. q5-30 chép
    dòng KẾT QUẢ TÍNH làm quote, và phép tính còn sai: viết 0,5% thành `0.05`, ra 600.000 thay vì 60.000. Cả ba
    lượt có 13 trích dẫn bị loại, cả 13 đều là quote bịa: 8 lần chép nhãn hiệu lực trong ngoặc, 3 lần chép dòng
    KẾT QUẢ TÍNH, 2 lần chép quote của ví dụ. #99 sửa ở prompt `generate`, lý do loại khi sinh lại, và lời nhắc
    của `agent/calc_check.py` sau mỗi lượt `calculate`.

### Tác dụng của B ("dừng sớm") và C (#94)

- **B (dừng sớm):** 34/38 so với A 32/38, cứu q2-05 (12 lượt xuống 3) và q5-01. Lượt tool trung bình giảm nhẹ
  (5,0 xuống 4,7) nhưng số câu dùng hết 12 lượt không giảm (8 lên 9) và lượt `LỖI` tăng (12 lên 19): quy tắc không
  giải quyết kiểu lỗi gọi lặp ở nhóm 3. Quyết định (@qhuyitb, 26/10): không đưa quy tắc này vào prompt; thay bằng
  luật tất định trong `agent_retrieve` ở #99 (`MAX_UNPRODUCTIVE_CALLS=2`, deviation #55).
- **C (#94):** 33/38 so với A 32/38, cứu q2-05. Tác dụng rõ nhất là ở câu hỏi lại: số câu còn chép cụm cũ
  "(loại hợp đồng, ai chấm dứt hợp đồng...)" giảm từ 7 (A) xuống 2 (C: q4-05, q5-28) và `clarify` giảm từ 8 xuống
  5. Nhóm 4 vẫn ra 4 `clarify` như A, chỉ là ít chép mẫu hơn, nên #94 chưa giải quyết hết việc câu nhóm 4 bị
  hỏi lại thay vì từ chối.

### Điều chưa chắc và chưa làm

- **Nhiễu:** mỗi cấu hình chỉ chạy một lượt, nhiệt độ lấy mẫu 0,6, nên chênh 1–2 câu trên 38 có thể một phần là
  nhiễu (đặc biệt q5-01, vừa trượt ở A vừa trúng ở B). Muốn kết luận chắc về B và C cần chạy lặp ít nhất hai lần
  mỗi cấu hình. Nhiệt độ cũng cần kiểm: `config.py` mặc định `LLM_TEMPERATURE` 0.1, nhưng lượt này ghi vLLM dùng
  0,6; buổi sau ghi nhiệt độ thực tế gửi đi vào kết quả.
- **Chưa đo:** câu Thông tư (q2-31 ở dev; q2-32 đến q2-35 ở test, chạy một lần ở cuối), sinh lại metadata
  `11591:21`. Gộp vào buổi GPU kế tiếp.
- **Chi phí thật:** chờ Huy (Billing). Máy đầu tải chỉ khoảng 2,6 MB/s (image chung, cài tay vLLM) nên bị hủy; máy thứ hai (tải 28,8 MB/s) chạy cả `llm-check`, `rerank-check` và ba lượt trên.

### Soát lại ngày 26/10 (sau PR #97)

**So với bản cơ sở chưa công bằng:** lượt cơ sở `dev-20261022-141447` chạy `verify=False` (không kiểm trích dẫn) và
trả lời 4/5 câu nhóm 4 ngoài phạm vi. Trên 43 câu chung của bản cơ sở và ba lượt A, B, C:

| | Bản cơ sở | Agent A / B / C |
|---|---:|---:|
| Precision trích dẫn | 0,70 | 0,94 |
| Recall trích dẫn | 0,63 | 0,56–0,59 |
| Nhóm 4 không trả lời | 1/5 | 5/5 |
| Nhóm 3 trúng nhãn | 3/6 | 4/6 |
| Nhóm 5 đúng con số (`number_correct`) | 4/7 | 3 / 5 / 3 |

Agent mất đúng bốn câu ở cả ba lượt so với bản cơ sở: q3-18, q3-22, q5-28, q5-30, và cả bốn đều do các lỗi ở mục
"Bug tìm thấy ở buổi này" (gọi lặp tool, lọc theo số hiệu đoán sai, quote bịa, tính sai tỷ lệ). Agent thắng q3-06,
q3-12, q3-21 (lượt B thắng thêm q5-01). Nhóm 1–2 bản cơ sở đã trúng 12/12 và 13/13 nên agent chỉ có thể bằng.

**Bug dữ liệu phát hiện khi soát quote:** cleaner chèn dấu cách vào giữa chữ khi nguồn tách một chữ ra nhiều thẻ
inline ("Đ i ều 24a", "h ợ p đ ồ ng" ở NĐ 88/2015); 874 văn bản bị ảnh hưởng. Sửa ở #100, cần xử lý lại và index
lại thành v9.

**Bản sửa:** #99 (tool calling, quote, `calculate`, dừng sớm, nới bộ lọc, `grade_log` trong jsonl) và #100
(cleaner). Buổi đo lại làm theo issue #78 mục 6: agent và bản cơ sở `--verify`, mỗi cấu hình 2 lượt.

### Phụ lục: số liệu đầy đủ của ba lượt

**Các dòng tổng kết cuối mỗi lượt** (in bởi `make agent-dev`; issue #78 yêu cầu ghi lại):

| | A | B (dừng sớm) | C (#94) |
|---|---|---|---|
| `answered` / `gold_hit` | 32 / 32 | 34 / 34 | 33 / 33 |
| `refused` | 2/2 | 2/2 | 2/2 |
| route đúng | 45/45 | 45/45 | 45/45 |
| route kỳ vọng → thực tế | `refuse→refuse` 2, `retrieve→retrieve` 43 | như A | như A |
| nhóm 2 tách từ 2 câu con | 2/13 | 2/13 | 2/13 |
| đoạn từ câu con trong ngữ cảnh | 39/343 | 40/338 | 40/334 |
| lượt tool/câu | trung bình 5,0; p95 12; tối đa 12 | trung bình 4,7; p95 12; tối đa 12 | trung bình 4,8; p95 12; tối đa 12 |
| câu bị cắt ngân sách (`truncated`) | 15 | 16 | 15 |
| số vòng truy xuất | 1 vòng 30, 2 vòng 7, 3 vòng 6 | 1 vòng 31, 2 vòng 6, 3 vòng 6 | 1 vòng 31, 2 vòng 6, 3 vòng 6 |
| `grade_context` lần cuối | `ambiguous` 8, `correct` 34, `incorrect` 1; bỏ qua LLM 20/43 | `ambiguous` 8, `correct` 34, `incorrect` 1; bỏ qua LLM 20/43 | `ambiguous` 5, `correct` 37, `incorrect` 1; bỏ qua LLM 20/43 |
| outcome | `answered` 32, `clarify` 8, `no_basis` 3 | `answered` 34, `clarify` 8, `no_basis` 1 | `answered` 33, `clarify` 5, `no_basis` 5 |
| tool đã gọi | `search_legal` 84, `get_related_documents` 58, `get_document` 41, `get_document_status` 31, `keyword_search` 9, `calculate` 6, `check_source` 5, `lookup_definition` 1 | `search_legal` 91, `get_document_status` 44, `get_document` 32, `get_related_documents` 31, `keyword_search` 11, `calculate` 7, `check_source` 3, `lookup_definition` 1 | `search_legal` 83, `get_document` 54, `get_related_documents` 43, `get_document_status` 27, `check_source` 8, `keyword_search` 8, `calculate` 6, `lookup_definition` 1 |

Điểm đáng chú ý trong số tool đã gọi: ở B `get_document_status` tăng từ 31 lên 44 trong khi `get_related_documents`
giảm từ 58 xuống 31 (chưa rõ do quy tắc "dừng sớm" hay do nhiễu giữa các lượt, vì mỗi cấu hình chỉ chạy một lần);
ở C `get_document` tăng từ 41 lên 54 và `check_source` từ 5 lên 8.

**Từng câu** (cột "cơ sở" là bản truy xuất một lần `dev-20261022-141447`). Câu có nhãn: `✓`/`✗` là trúng/trượt nhãn,
số sau dấu là số lượt tool, chữ sau số là outcome nếu không phải `answered`. Câu nhóm 4 (không có nhãn) và câu `refuse`
ghi outcome và số lượt tool. Mọi câu là 45 câu dev gốc (`questions_main.jsonl`, trước khi thêm q2-31 đến q2-35):

| Câu | Nhóm | Cơ sở | A | B | C |
|---|---:|---|---|---|---|
| q1-01 | 1 | ✓ | ✓ 1 | ✓ 1 | ✓ 1 |
| q1-02 | 1 | ✓ | ✓ 1 | ✓ 1 | ✓ 1 |
| q1-06 | 1 | ✓ | ✓ 2 | ✓ 2 | ✓ 2 |
| q1-09 | 1 | ✓ | ✓ 1 | ✓ 1 | ✓ 1 |
| q1-16 | 1 | ✓ | ✓ 3 | ✓ 1 | ✓ 2 |
| q1-19 | 1 | ✓ | ✓ 1 | ✓ 1 | ✓ 1 |
| q1-25 | 1 | ✓ | ✓ 2 | ✓ 4 | ✓ 2 |
| q1-28 | 1 | ✓ | ✓ 2 | ✓ 2 | ✓ 2 |
| q1-30 | 1 | ✓ | ✓ 4 | ✓ 2 | ✓ 4 |
| q1-34 | 1 | ✓ | ✓ 4 | ✓ 1 | ✓ 4 |
| q1-35 | 1 | ✓ | ✓ 1 | ✓ 1 | ✓ 1 |
| q1-36 | 1 | ✓ | ✓ 4 | ✓ 3 | ✓ 4 |
| q2-01 | 2 | ✓ | ✓ 3 | ✓ 3 | ✓ 3 |
| q2-02 | 2 | ✓ | ✓ 2 | ✓ 2 | ✓ 2 |
| q2-05 | 2 | ✓ | ✗ 12 clarify | ✓ 3 | ✓ 8 |
| q2-10 | 2 | ✓ | ✓ 4 | ✓ 4 | ✓ 4 |
| q2-13 | 2 | ✓ | ✓ 1 | ✓ 1 | ✓ 1 |
| q2-14 | 2 | ✓ | ✓ 1 | ✓ 1 | ✓ 1 |
| q2-16 | 2 | ✓ | ✓ 1 | ✓ 1 | ✓ 1 |
| q2-18 | 2 | ✓ | ✓ 1 | ✓ 1 | ✓ 1 |
| q2-20 | 2 | ✓ | ✓ 3 | ✓ 4 | ✓ 3 |
| q2-21 | 2 | ✓ | ✓ 12 | ✓ 4 | ✓ 12 |
| q2-23 | 2 | ✓ | ✓ 5 | ✓ 5 | ✓ 5 |
| q2-25 | 2 | ✓ | ✓ 10 | ✓ 7 | ✓ 10 |
| q2-28 | 2 | ✓ | ✓ 5 | ✓ 5 | ✓ 5 |
| q3-06 | 3 | ✗ | ✓ 11 | ✓ 8 | ✓ 8 |
| q3-10 | 3 | ✓ | ✓ 12 | ✓ 12 | ✓ 12 |
| q3-12 | 3 | ✗ | ✓ 4 | ✓ 4 | ✓ 4 |
| q3-18 | 3 | ✓ | ✗ 12 clarify | ✗ 12 clarify | ✗ 10 no_basis |
| q3-21 | 3 | ✗ | ✓ 3 | ✓ 2 | ✓ 3 |
| q3-22 | 3 | ✓ | ✗ 12 clarify | ✗ 12 clarify | ✗ 3 no_basis |
| q4-02 | 4 | — | refused | refused | refused |
| q4-05 | 4 | no_basis | clarify 9 | clarify 12 | clarify 12 |
| q4-08 | 4 | answered | clarify 7 | clarify 12 | clarify 11 |
| q4-09 | 4 | — | refused | refused | refused |
| q4-17 | 4 | answered | no_basis 12 | no_basis 12 | no_basis 12 |
| q4-21 | 4 | answered | clarify 12 | clarify 12 | clarify 12 |
| q4-25 | 4 | answered | clarify 6 | clarify 6 | clarify 12 |
| q5-01 | 5 | ✗ | ✗ 3 no_basis | ✓ 2 | ✗ 3 no_basis |
| q5-02 | 5 | ✓ | ✓ 2 | ✓ 3 | ✓ 2 |
| q5-08 | 5 | ✓ | ✓ 2 | ✓ 2 | ✓ 2 |
| q5-10 | 5 | ✓ | ✓ 2 | ✓ 4 | ✓ 2 |
| q5-21 | 5 | ✓ | ✓ 2 | ✓ 2 | ✓ 2 |
| q5-28 | 5 | ✓ | ✗ 12 clarify | ✗ 12 clarify | ✗ 12 clarify |
| q5-30 | 5 | ✓ | ✗ 4 no_basis | ✗ 12 clarify | ✗ 4 no_basis |

Đọc nhanh: câu có `✓` ở cả bốn cột (phần lớn nhóm 1 và 2) ổn định giữa các lượt; câu đổi kết quả giữa các lượt
(q2-05, q5-01) hoặc trượt ở cả ba lượt (q3-18, q3-22, q5-28, q5-30) là những câu cần xem lại. Số lượt tool lớn
(từ 10) thường đi cùng outcome `clarify` hoặc `no_basis`, nhưng không phải luôn luôn: ở lượt A có 10 câu dùng từ 10
lượt thì 4 câu vẫn `answered` (q3-06, q3-10, q2-21, q2-25), ở B chỉ 1 trên 9 (q3-10), ở C 3 trên 10 (q3-10, q2-21, q2-25).

## Đo lại sau #105, #108 và hai vòng sửa bug (2026-10-26 tối)

**Cấu hình chung:** Qwen3-14B-AWQ qua vLLM 0.11.0 (`--gpu-memory-utilization 0.80`) và reranker `vllm` (`0.08`)
chung một RTX 3090 (Vast.ai, Tây Ban Nha, 0,2167 USD/giờ), `rerank-check` KHỚP (chênh điểm lớn nhất 0,0006),
index **v9**, `HITL_ENABLED=false`, temperature 0,1, seed 42 (từ #108 ghi trong `config` của jsonl). 49 câu dev,
42 câu có nhãn. **Mỗi cấu hình chạy một lượt** (người dùng chốt vì ngân sách), nên chênh 1–2 câu chưa kết luận được.

| Lượt | Code | File |
|---|---|---|
| Agent L1 | `main` `4c19381` (#105, #108) | `agent-dev-20261026-211806.jsonl` |
| Cơ sở | `main` `4c19381`, `--verify` | `dev-20261026-214117.jsonl` |
| Agent vòng 1 | L1 + 4 bug code (nhãn hiệu lực theo `as_of`, số hiệu văn bản thay thế, passage_id ở `get_related_documents`, "Điều không có" không phải "không thấy văn bản") | `agent-dev-20261026-fix-L1.jsonl` |
| Agent vòng 2 | vòng 1 + tự `search_legal` khi cả lượt không có đoạn, phép tính phải được trích, so id Khoản/Điều | `agent-dev-20261026-round2.jsonl` |

Ba bản sửa sau lượt vòng 2 (gợi ý quote khi trùng đoạn khác, `closest_line` theo từ, bỏ `validity` thừa ở tool
tra cứu) **chưa được đo**.

### Trúng nhãn trên 42 câu có nhãn

| Nhóm | Agent L1 | Agent vòng 1 | Agent vòng 2 | Cơ sở |
|---|---:|---:|---:|---:|
| 1 (12) | 12 | 12 | 12 | 12 |
| 2 (16) | 14 | 14 | 14 | 16 |
| 3 (6) | 2 | 2 | 3 | 2 |
| 5 (8) | 7 | 7 | 6 | 8 |
| **Tổng** | **35** | **35** | **35** | **38** |

### `make eval-citations` (số chính, không dùng `gold_hit`)

| | Agent L1 | Agent vòng 1 | Agent vòng 2 | Cơ sở |
|---|---:|---:|---:|---:|
| cit P / cit R | 0,900 / 0,522 | 0,906 / 0,522 | **0,922** / 0,522 | 0,746 / **0,551** |
| Kết quả số đúng (nhóm 5) | **0,750** | **0,750** | 0,625 | 0,375 |
| Nhóm 4 bị `answered` | **0/5** | **0/5** | **0/5** | 4/5 |
| answered / clarify / refused / no_basis | 0,755 / 0,102 / 0,041 / 0,102 | 0,755 / 0,143 / 0,041 / 0,061 | 0,755 / 0,163 / 0,041 / 0,041 | 0,979 / 0 / 0 / 0,021 |
| p50 / p95 (s) | 22,2 / 54,3 | 21,3 / 54,7 | 20,8 / 51,9 | 8,1 / 12,2 |
| Lời gọi tool viết thành chữ không đọc được | 0 | 0 | 0 | — |

`gold_hit` chỉ kiểm trích dẫn: q5-28 tính 5.100.000 đồng (đáp án 4.300.000, mô hình dựng 45% + 2%/năm dù trích đúng câu
"40% … thêm 1%" cho nam 15–20 năm) vẫn là "trúng"; `eval-citations` tính sai. Từ #108 (gỡ `doc_types`) không còn câu nào
mô hình viết lời gọi tool thành chữ (26/10 chiều: 9–10 câu mỗi lượt).

### Câu có kết quả khác nhau (L1 | vòng 1 | vòng 2 | cơ sở)

| Câu | Kết quả | Nguyên nhân |
|---|---|---|
| q2-31 | . . . T | `grade_context` chấm mơ hồ cả 3 vòng dù đủ 3 văn bản đúng → `clarify` (hành vi mô hình) |
| q2-36 | . . . T | trích Điều 28 dù Điều 21 có trong ngữ cảnh (chọn trích dẫn) |
| q3-06 | . T T . | vòng 1 sửa nhãn hiệu lực theo `as_of`: hết chép nhãn làm quote |
| q3-10 | . . T T | vòng 2 tự `search_legal` khi cả lượt chỉ gọi tool hiệu lực/quan hệ |
| q3-12 | T . . . | mô hình tìm bỏ mất ngày, 38/2022 không vào top 10 (deviation #61) |
| q3-18 | . . . . | 9/10 ứng viên không có hiệu lực vào 14/04/2020, 95/2013 không vào top 10 (deviation #61) |
| q3-21 | T T T . | |
| q3-22 | . . . T | `clarify` (mơ hồ) |
| q5-10 | . . . T | quote bỏ chữ của Điều 98 trùng nguyên văn 338/2025 Điều 22, lý do loại bảo "sửa passage_id" nên lượt sinh lại trích văn bản sai (đã sửa sau lượt vòng 2) |
| q5-30 | T T . T | vòng 2: câu hỏi có nhiều mức đóng, mô hình hỏi lại (`clarify`) |

So với 26/10 chiều (q3-12, q5-10 mất ở cả hai lượt): soát v8 so với v9 cho cùng thứ hạng đoạn đúng ở mọi truy vấn của hai
câu, nên không do index (TODO).

### Phân loại lỗi của agent ở lượt vòng 2 (7 câu trượt và q5-28 sai số)

| Câu | Loại lỗi | Ghi chú |
|---|---|---|
| q2-31 | Mô hình (chấm ngữ cảnh) | đủ 3 văn bản đúng, `grade_context` chấm mơ hồ 3 vòng → `clarify` |
| q2-36 | Mô hình (chọn trích dẫn), một phần truy xuất | trích Điều 28 thay Điều 21; TT 10/2020 không được tìm ra |
| q3-12 | Mô hình (viết truy vấn) và thiết kế truy xuất | truy vấn bỏ mất ngày; lọc ngày chạy sau khi tìm (#61) |
| q3-18 | Thiết kế truy xuất và dữ liệu nguồn | 9/10 ứng viên bị lọc theo ngày; nguồn thiếu `eff_to` của 95/2013 (#61) |
| q3-22 | Mô hình (chấm ngữ cảnh) | văn bản đúng có trong ngữ cảnh nhưng `clarify`; bug nhãn hiệu lực các lượt trước đã sửa |
| q5-10 | Code (đã sửa sau lượt này, chưa đo) | số đúng; lý do loại quote bảo "sửa passage_id" nên trích văn bản sai |
| q5-30 | Mô hình, một phần câu hỏi | nhiều mức đóng theo điều kiện, mô hình hỏi lại |
| q5-28 (tính là trúng) | Mô hình (suy luận chọn nhánh) | 45% + 2%/năm thay vì 40% + 1%/năm; đang tắt thinking (#60) |

Tổng: mô hình 5 câu, thiết kế truy xuất hoặc dữ liệu 2 câu (cùng nhóm 3, #61), code 1 câu (đã sửa). Kiểu lặp lại nhiều
nhất là **`grade_context` chấm mơ hồ dù ngữ cảnh đủ** (q2-31, q3-22; q5-30 hỏi lại cùng hướng): xem có giảm khi bật
thinking (#60) ở buổi GPU sau rồi mới tính đổi gì ở node này, không chỉnh prompt hay ngưỡng theo các câu trên.

### Soát lại bằng trace Langfuse (2026-10-27)

Đọc từng bước của 7 câu trượt trong session `agent-20261026-221159` (lượt vòng 2) qua
`GET /api/public/v2/observations` (API cũ đã khóa với tổ chức tạo sau 16/09/2026). Bảng trên đoán một phần
nguyên nhân từ jsonl; dưới đây là thứ trace cho thấy.

| Câu | Bug (đã có bản sửa) | Hành vi mô hình (không sửa) |
|---|---|---|
| q3-12 | 4 nghị định cũ thiếu `eff_to` nên `filter_validity` giữ "không rõ ngày" (`fix/derive-eff-to`); lọc ngày sau top 10 nên 38/2022 không vào (`feature/as-of-filter`); `get_related_documents(90/2019, replacement, out)` trả 157/2018 (văn bản 90/2019 đã thay) và không thấy quan hệ câu chữ 38/2022 → 90/2019 (`fix/related-direct-replacer`) | truy vấn bỏ mất ngày |
| q3-18 | lọc ngày sau top 10: 95/2013 ngoài top 10, `filter_validity` loại 9/10 (#61); 88/2015 thiếu `eff_to`; quote chép nhãn hiệu lực bị chẩn đoán là "phép tính" (tên 88/2015 có ký tự xuống dòng, ngày "14/04/2020" khớp mẫu chia) nên lượt sinh lại chép y hệt (`fix/quote-label-reason`) | truy vấn bỏ mất ngày; gọi song song 4 `get_document_status`; `grade_context` chấm `correct` khi chỉ còn một Khoản của 88/2015 |
| q3-22 | 28/2020 và 88/2015 thiếu `eff_to` nên giữ ở 09/09/2026 (`fix/derive-eff-to`); quote chép nhãn hiệu lực (#109 và `fix/quote-label-reason`); `validity` thừa ở `get_document_status` báo `LỖI` (#109) | |
| q5-10 | lý do loại chỉ bảo "sửa passage_id" nên lượt sinh lại trích 338/2025 (#109) | quote bỏ 26 ký tự giữa câu; bị loại nhất quán ở mọi vị trí và bước cửa sổ, không do `_fuzzy_in` |
| q2-31 | | `grade_context` nói câu hỏi không nêu quy mô dù prompt có "400 người lao động" (đã kiểm prompt gửi đi) |
| q2-36 | | Điều 21 đứng hạng 1 sau rerank nhưng `generate` trích Điều 28; TT 10/2020 không trong 10 kết quả tìm |
| q5-30 | | ngữ cảnh có 58/2020 Điều 4 (hạng 2), câu hỏi nói "mức bình thường", `grade_context` vẫn chấm mơ hồ 3 vòng |

Kiểu lặp lại của hành vi mô hình: `grade_context` chấm sai (q2-31, q5-30, q3-18 theo chiều ngược lại) và
chọn trích dẫn (q2-36). Không chỉnh prompt hay ngưỡng theo các câu này (TODO).

## Đo lại sau #99, #100, #104: hai lượt agent và hai lượt cơ sở trên 49 câu dev (2026-10-26, issue #78)

**Cấu hình:** Qwen3-14B-AWQ qua vLLM 0.11.0 (`--gpu-memory-utilization 0.80`) và reranker
`BAAI/bge-reranker-v2-m3` qua `vllm serve --task score` (`0.08`) chung một card RTX 3090 (Vast.ai,
0,2410 USD/giờ), `RERANKER_BACKEND=vllm`. Mã nguồn là `main` ở `17a170d` (có #99, #100, #103, #104),
index **v9** (32.729 point, đã index lại sau #100), `HITL_ENABLED=false`. Chạy trên `questions.jsonl`
hiện tại: **49 câu dev** (45 câu gốc và 4 câu mới q2-31, q2-36, q2-38, q5-33), trong đó **42 câu có nhãn**
(38 gốc và 4 mới). Mỗi cấu hình chạy hai lượt.

| Lượt | Lệnh | File kết quả |
|---|---|---|
| Agent L1 | `make agent-dev ARGS="--limit 0"` | `agent-dev-20261026-171325.jsonl` |
| Agent L2 | như trên | `agent-dev-20261026-173102.jsonl` |
| Cơ sở L1 | `make baseline-dev ARGS="--verify --limit 0"` | `dev-20261026-180931.jsonl` |
| Cơ sở L2 | như trên | `dev-20261026-181616.jsonl` |

Bản cơ sở chạy 47 câu (không có hai câu `refuse` q4-02 và q4-09). Hai lượt cơ sở chạy đầu tiên
(`dev-20261026-174942.jsonl`, `dev-20261026-175453.jsonl`) lỗi 4 và 6 câu vì mất kết nối với reranker,
**không dùng để so sánh**: xem mục "Bug tìm thấy ở buổi này".

### Đính chính: nhiệt độ lấy mẫu thực tế là 0,1, không phải 0,6

Các mục 25/10 ở trên (và `llm-setup.md`) ghi vLLM "tự áp `temperature 0,6`". Số 0,6 là tham số mặc định
vLLM in ra lúc khởi động, chỉ dùng khi client **không** gửi `temperature`. Client của repo có gửi:
`chat_model(settings)._default_params` cho `{'model': 'Qwen/Qwen3-14B-AWQ', 'temperature': 0.1, 'seed': 42}`
(`src/lawrag/agent/llm.py`, `LLM_TEMPERATURE=0.1` trong `.env`). Vậy nhiệt độ thực tế là **0,1** và seed 42;
`top_k 20` và `top_p 0,95` vẫn là mặc định của vLLM vì client không gửi. File jsonl **không ghi**
`temperature`, `seed` hay `max_tokens` vào `config`, nên chỉ kiểm lại được bằng cách đọc mã như trên.
Đề xuất: thêm `llm_temperature` và `llm_seed` vào `config` của `run_baseline` (chưa làm).

### Trúng nhãn trên 42 câu có nhãn

| Nhóm | Agent L1 | Agent L2 | Cơ sở L1 | Cơ sở L2 |
|---|---:|---:|---:|---:|
| 1 (12 câu) | 12 | 12 | 12 | 12 |
| 2 (16 câu) | 15 | 15 | 16 | 16 |
| 3 (6 câu) | 3 | 2 | 2 | 2 |
| 5 (8 câu) | 6 | 5 | 8 | 8 |
| **Tổng (42)** | **36** | **34** | **38** | **38** |

**Nhóm 4** (5 câu không nên trả lời, không tính vào bảng trên): số câu bị `answered` là **0** ở cả hai lượt
agent (5 câu `clarify`), và **4** ở cả hai lượt cơ sở (1 câu `no_basis`). Route đúng 49/49 và `refused` 2/2
ở cả hai lượt agent.

### Trúng nhãn trên 38 câu gốc (cùng mẫu số với lượt 25/10)

| Nhóm | Cơ sở 22/10 | A 25/10 | B 25/10 | C 25/10 | Agent L1 | Agent L2 | Cơ sở L1 | Cơ sở L2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 (12 câu) | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 |
| 2 (13 câu) | 13 | 12 | 13 | 13 | 13 | 13 | 13 | 13 |
| 3 (6 câu) | 3 | 4 | 4 | 4 | 3 | 2 | 2 | 2 |
| 5 (7 câu) | 6 | 4 | 5 | 4 | 5 | 5 | 7 | 7 |
| **Tổng (38)** | **34** | **32** | **34** | **33** | **33** | **32** | **34** | **34** |

Trên 38 câu gốc, agent 33 và 32 nằm trong vùng của A, B, C (32, 33, 34); bản cơ sở có `--verify` đạt 34, bằng
lượt cơ sở 22/10. **Bản sửa chưa cho thấy agent trúng nhãn nhiều hơn bản cơ sở**; chỗ agent hơn là nhóm 4
(không trả lời nhầm) và q3-21.

### Chỉ số phụ

| | A 25/10 | B 25/10 | C 25/10 | Agent L1 | Agent L2 |
|---|---:|---:|---:|---:|---:|
| Lượt tool trung bình (câu truy xuất) | 5,0 | 4,7 | 4,8 | 4,2 | 4,2 |
| Câu dùng hết 12 lượt | 8 | 9 | 7 | 2 | 2 |
| Câu mô hình không gọi tool (cảnh báo) | 12 | 9 | 12 | 9 | 10 |
| Lượt tool báo `LỖI:` | 12 | 19 | 16 | 1 | 1 |
| Câu dừng sớm vì không có đoạn mới | | | | 25 | 25 |
| Outcome `answered` / `clarify` / `no_basis` | 32 / 8 / 3 | 34 / 8 / 1 | 33 / 5 / 5 | 38 / 6 / 3 | 36 / 6 / 5 |
| Độ trễ p50 / p95 (s) | 17,3 / 42,0 | 16,1 / 39,1 | 18,5 / 46,9 | 15,5 / 45,2 | 15,4 / 41,8 |
| Tổng `latency_s` cả lượt (phút) | 15,1 | 15,2 | 16,8 | 17,1 | 17,0 |

Cột 25/10 chạy 45 câu, cột L1 và L2 chạy 49 câu. Thời gian `real` của lệnh: agent L1 17 phút 36 giây, L2 17 phút
26 giây. Độ trễ agent tính trên 49 câu gồm 2 câu `refuse` (khoảng 2 giây), nên p50 thấp hơn so với tính riêng
câu truy xuất.

Cơ sở: trúng nhãn như bảng trên; `answered` 46, `no_basis` 1 ở cả hai lượt; độ trễ p50 / p95 là 6,9 / 11,7 s
(L1) và 6,6 / 10,7 s (L2); tổng `latency_s` 6,0 và 5,6 phút; `real` 6 phút 44 giây và 6 phút 16 giây.

**Số lượt tool báo `LỖI:` giảm từ 12–19 xuống 1** và số câu dùng hết 12 lượt giảm từ 7–9 xuống 2: khớp với
mục đích của `toolbox.repair_args` ở #99 (chuyển `filters.top_k` ra ngoài). Số câu mô hình không gọi tool
(9–10) gần như không đổi so với 25/10 (9–12).

### Các câu có kết quả khác nhau giữa agent và cơ sở

Chỉ liệt kê câu có nhãn mà một trong bốn lượt trượt. Phần còn lại (33 câu) trúng ở cả bốn lượt.

| Câu | Nhóm | Agent L1 / L2 | Cơ sở L1 / L2 | Ghi chú |
|---|---:|---|---|---|
| q2-38 (mới) | 2 | trượt / trượt | trúng / trúng | Agent lọc `doc_types` `["Luật","Nghị định"]` ở lần tìm đầu, không ra TT18/2021, trích NĐ 145/2020 |
| q3-06 | 3 | trúng / trượt | trượt / trượt | Agent L2: `no_basis` |
| q3-12 | 3 | trượt / trượt | trượt / trượt | Agent `clarify`; ngữ cảnh thiếu NĐ 38/2022 (25/10 có) |
| q3-18 | 3 | trượt / trượt | trượt / trượt | Agent `no_basis`, kết thúc bằng hai lượt `get_document_status`, chưa gọi `get_document` |
| q3-21 | 3 | trúng / trúng | trượt / trượt | |
| q3-22 | 3 | trượt / trượt | trúng / trúng | Agent `no_basis`, kết thúc bằng hai lượt `get_document_status`, chưa gọi `get_document` |
| q5-10 | 5 | trượt / trượt | trúng / trúng | Agent `no_basis`: ngữ cảnh đủ (Điều 98 và NĐ 145) nhưng câu trích Điều 98 bị loại vì mô hình cắt bớt chữ khi trích |
| q5-30 | 5 | trượt / trượt | trúng / trúng | Agent `answered` số đúng (60.000 đồng) nhưng trích `88/2020/NĐ-CP`; điểm rerank cao nhất 0,992 nên `grade_context` bỏ qua LLM |
| q5-33 (mới) | 5 | trúng / trượt | trúng / trúng | Agent L2: `no_basis` |

**So với 25/10:** lấy lại **q5-28** (cả hai lượt), đúng kỳ vọng của #78; q2-05 trúng cả hai lượt. **Mất q3-12
và q5-10** ở cả hai lượt (A, B, C 25/10 đều trúng): hai lần chạy giống nhau nên không phải nhiễu. Giữa hai buổi
đổi hai thứ cùng lúc (index v9 sau #100 và mã #99, #104) nên chưa quy được nguyên nhân. Chưa lấy lại q3-22,
q5-30; q3-18 vẫn trượt như cũ. Agent đổi kết quả giữa hai lượt ở q3-06 và q5-33 (nhiễu).

### Reranker `vllm` chung card

`RERANKER_BACKEND=vllm make rerank-check` **KHỚP** trên 3 câu mẫu: chênh điểm lớn nhất 0,0003–0,0004 (ngưỡng
0,01), thứ tự 8 chunk đầu trùng, thang điểm trong [0, 1]. vLLM chấm 1,2–1,9 s mỗi câu so với 14–28 s của
reranker local trên CPU máy cá nhân (lần 25/10: 0,5–0,7 s và 13–19 s).

### Bug tìm thấy ở buổi này

- **Mất kết nối với reranker làm hỏng câu của bản cơ sở** (sửa ở #105). Hai lượt `baseline-dev --verify`
  đầu lỗi 4 câu (q1-36, q2-16, q5-28, q5-33) và 6 câu (thêm q1-09, q2-10) với
  `RemoteProtocolError: Server disconnected without sending a response`, lỗi sau khoảng 0,6 giây. Log của
  reranker vLLM không có dòng lỗi và server vẫn khỏe. Sau khi `VLLMReranker` và `TEIReranker` tự gọi lại tối
  đa 2 lần khi mất kết nối thì hai lượt chạy lại đều 0 lỗi. Nguyên nhân là suy luận từ việc lỗi biến mất
  sau khi sửa (nhiều khả năng service đóng kết nối nhàn rỗi), chưa có bằng chứng trực tiếp.
- Cảnh báo `Failed to export spans batch` vẫn in; lần này kèm
  `HTTPSConnectionPool(host='cloud.langfuse.com', port=443): Read timed out`, nên nghiêng về mạng máy cá nhân
  chậm khi gửi trace. Không ảnh hưởng số đo (jsonl đủ 49 câu). Chưa mở Langfuse xem trace có lên không.

### Phát hiện cần quyết

1. **Agent hay loại Thông tư khỏi tìm kiếm.** Trong 79 (L1) và 80 (L2) lần `search_legal`/`keyword_search`,
   64 lần ở mỗi lượt có lọc `doc_types`, trong đó **25 lần (39%) chỉ chọn `["Luật","Nghị định"]`**, ở 15 câu,
   hai lượt giống nhau. q2-38 (đáp án ở TT18/2021) lọc kiểu này ở lần tìm đầu nên không ra TT18; bản cơ sở không lọc
   thì trúng. Cần sửa prompt hoặc công cụ; theo quy tắc sửa thiết kế lớn phải hỏi @qhuyitb trước.
2. **Luật dừng sớm** (`MAX_UNPRODUCTIVE_CALLS=2`) cắt 25 câu mỗi lượt; riêng nhóm 2 và 3 có 14 câu, 4 câu trượt
   (q2-38, q3-12, q3-18, q3-22). q3-18 và q3-22 dừng sau hai lượt `get_document_status` liền nhau mà chưa lần
   nào gọi `get_document`; q2-38 lặp lời gọi y hệt 5 lần (trả từ cache). Cân nhắc miễn `get_document_status`
   và `get_related_documents` khỏi bộ đếm.
3. **q5-30:** điểm rerank 0,992 nên `grade_context` bỏ qua LLM, nhưng trích nhầm văn bản; chỉ một câu nên chưa
   đủ để đổi `GRADE_SKIP_HIGH`. q2-05 (câu bị nghi chấm mơ hồ dù đủ dữ kiện) cũng bỏ qua LLM với điểm 0,999 và
   trúng cả hai lượt: không bị chấm mơ hồ ở lần chạy này.
4. **`generate` lỗi JSON:** 0 ở cả hai lượt agent, chưa cần tăng `LLM_MAX_TOKENS`.

### Điều chưa chắc và chưa làm

- Số mẫu nhỏ, một lượt dao động 1–2 câu (q3-06 và q5-33 đổi kết quả giữa hai lượt agent), nên chênh 1–2 câu
  giữa các cấu hình chưa kết luận được.
- "Trúng nhãn" chỉ đo đoạn đúng có nằm trong ngữ cảnh hay không, chưa đo câu trả lời đúng hay sai.
- Nguyên nhân mất q3-12 và q5-10 so với 25/10 chưa rõ (index v9 hay mã #99, #104).
- 9 câu test của #103 chưa chạy (theo quy tắc test chỉ chạy một lần ở cuối); mới có 4 câu dev (q2-31, q2-36,
  q2-38, q5-33). Ở lượt agent L1, q2-31 và q2-36 trích Thông tư (TT19/2016, TT10/2020), q5-33 chỉ trích
  Luật 84/2015 dù trúng nhãn, q2-38 không có Thông tư trong trích dẫn.
- Chưa soát lời nhắc tỷ lệ nhóm 5 của #104: q5-04, q5-05, q5-11, q5-12 không nằm trong tập dev.

### Chi phí và thời gian

Giá thuê, giờ thuê, số liệu từng bước: `docs/notes/vllm-on-gpu.md`, dòng 2026-10-26.

## Hiệu lực suy từ câu chữ: soát tay 40 quan hệ và 20 cảnh báo (2026-10-28, issue #81 mục 3)

**Dữ liệu duyệt:** `data/processed/text_relations.jsonl` (550 quan hệ) và `validity_hints.jsonl` (223 văn bản, 248 cảnh
báo: loại B 75, loại C 173). Hai file tạo ngày 26/10 lúc 15:20 và 15:21, **trước #110** (27/10). Mẫu lấy ngẫu nhiên có phân tầng
theo loại, seed 20261028, vì loại hiếm (`repeal_provisions` 25 dòng, `whole_except` 5 dòng) không xuất hiện nếu lấy
ngẫu nhiên thuần.

**Cách duyệt:** với mỗi quan hệ, đọc câu gốc (`evidence`) cùng đoạn chữ ngay trước nó lấy từ văn bản nguồn (động từ
"bãi bỏ", "thay thế" của mục liệt kê thường nằm ở câu dẫn) và trả lời hai câu hỏi: loại đúng không, đích đúng không
(số hiệu trong câu có đúng là văn bản được ghi hay không). Với mỗi cảnh báo, so tên, ngày ban hành và hiệu lực của hai
văn bản rồi chọn hợp lý, không hợp lý hoặc không rõ.

### 40 quan hệ từ câu chữ

| Loại | Mẫu | Loại đúng | Đích đúng |
|---|---:|---:|---:|
| `expire` | 15 | 15 | 15 |
| `repeal` | 11 | 11 | 10 |
| `replace` | 8 | 8 | 7 |
| `repeal_provisions` | 3 | 3 | 3 |
| `whole_except` | 3 | 3 | 3 |
| **Tổng** | **40** | **40** | **38** |

Hai dòng sai đích đều do số hiệu không có năm trùng với một văn bản khác:

| Mục | Nguồn | Kho chọn | Câu gốc nêu |
|---|---|---|---|
| 3 | TTLT 35/2005/TTLT/BLĐTBXH-BTC (Điều VII) | 06/LB-TT ban hành 04/02/1994 | 06/LB-TT ngày 28/02/1997 (hướng dẫn chế độ bồi dưỡng) |
| 31 | NĐ 105/2003/NĐ-CP (Điều 19) | NĐ 58/CP ban hành 31/05/1997 (trả lương) | NĐ 58/CP ngày 03/10/1996 (giấy phép lao động cho người nước ngoài) |

**Đã được #110 sửa:** #110 truyền ngày ban hành vào `same_document`, nên năm ghi sau số hiệu lệch năm văn bản trong
kho thì không nhận. Chạy lại phần trích quan hệ bằng code hiện tại cho hai văn bản nguồn trên (không ghi đè dữ liệu):
cả hai dòng không còn xuất hiện, và số quan hệ trích được giảm từ 550 xuống 544. Test của #110
(`tests/processing/test_text_relations.py`, trường hợp NQ 102 năm 2018 và 2020) đã bao kiểu lỗi này, nên không thêm
test. Không có kiểu lỗi nào xuất hiện từ 3 mục trở lên.

### 20 cảnh báo `validity_hints`

| Loại | Mẫu | Hợp lý | Không hợp lý | Không rõ |
|---|---:|---:|---:|---:|
| B ("có thể đã được thay bởi X") | 10 | 4 | 5 | 1 |
| C ("hướng dẫn A, nay đã hết hiệu lực") | 10 | 6 | 3 | 1 |
| **Tổng** | **20** | **10** | **8** | **2** |

Cảnh báo không hợp lý, theo nguyên nhân:

| Loại | Nguyên nhân | Ví dụ |
|---|---|---|
| B (5) | Tiêu đề gần trùng nhưng là văn bản theo năm, theo đợt hoặc theo phạm vi khác, không phải văn bản thay thế | 03/2015 và 35/2018/TT-BLĐTBXH (mức điều chỉnh lương theo năm); 1069/1998 và 861/2000/QĐ-BLĐTBXH (mức bình quân công bố theo năm); 127/2008 và 169/2008/QĐ-TTg (hai đợt trợ cấp); 08/2006 và 03/2011/TT-BLĐTBXH (hai công trình thủy điện khác nhau) |
| B (1) | Cùng chủ đề nhưng văn bản sau không bãi bỏ văn bản trước | 06/2014 và 54/2016/TT-BLĐTBXH (54/2016 bãi bỏ TT 07/2014 và TT 46/2015, không bãi bỏ TT 06/2014) |
| C (1) | Chính văn bản bị cảnh báo là văn bản mới làm văn bản tiền nhiệm hết hiệu lực | 233/2025/NĐ-CP |
| C (1) | Văn bản được hướng dẫn thực ra còn hiệu lực | 20/2021/TT-BLĐTBXH (hướng dẫn 35/2017/TT-BLĐTBXH, còn hiệu lực) |
| C (1) | Văn bản được hướng dẫn chỉ hết hiệu lực một phần | 23/2014/TT-BLĐTBXH (hướng dẫn NĐ 03/2014/NĐ-CP) |

Hai cảnh báo không rõ: 46/2019/TT-BTC (loại B; hai thông tư cùng tên nhưng gắn với nghị định điều chỉnh lương cơ sở ở
thời kỳ khác nhau, chỉ từ tiêu đề không kết luận được) và 33/2006/QĐ-TTg (loại C; cảnh báo ghi "hướng dẫn **Không số**",
tức văn bản được hướng dẫn không có số hiệu để xác minh).

Cảnh báo loại B chỉ hợp lý 4/10, thấp hơn loại C (6/10). Tác động bị giới hạn: `validity_hint` chỉ thành ghi chú
"cần kiểm hiệu lực" trong `filter_validity` và trong kết quả `get_document_status`, **không loại đoạn** khỏi ngữ cảnh,
nên cảnh báo thừa chỉ thêm một dòng nhắc chứ không làm mất thông tin.

### Điều chưa chắc và đề xuất

- Mẫu nhỏ: 40 trong 550 quan hệ và 20 trong 248 cảnh báo; 2 lỗi trên 40 chỉ cho biết tỷ lệ lỗi cỡ vài phần trăm, không
  đủ để loại trừ lỗi hiếm hơn. Số quan hệ giảm 6 (550 xuống 544) khi chạy lại bằng code hiện tại; mới xác nhận 2 trong 6 là hai dòng trên, 4 quan hệ còn lại chưa kiểm.
- Đề xuất cho @qhuyitb, chưa kiểm trên dữ liệu: loại B bỏ cảnh báo khi tiêu đề có năm, tháng, đợt hoặc tên địa điểm
  khác nhau (văn bản theo kỳ), và khi văn bản mới ghi rõ phạm vi khác; loại C bỏ cảnh báo khi chính văn bản bị cảnh báo
  là văn bản làm tiền nhiệm hết hiệu lực, khi văn bản được hướng dẫn còn hiệu lực hoặc chỉ hết hiệu lực một phần, và
  khi văn bản được hướng dẫn không có số hiệu.
- Chưa làm: chạy lại `make process` để sinh `text_relations.jsonl` mới bằng code hiện tại, làm xong mới có số quan hệ
  chính thức (544).
