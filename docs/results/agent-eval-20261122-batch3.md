# Đo chính thức trên batch 3 (150 câu), 22/11/2026

Lượt đo chính thức duy nhất sau khi đóng băng (`freeze-20261122.md`): commit `4fe9bdb`, index
`2026-10-01-v11`, Qwen3-14B-AWQ trên vLLM 0.11.0, reranker bge-reranker-v2-m3 chạy `--task score`
cùng card. Bộ câu hỏi `data/testset/questions_batch3.jsonl` (PR #138): nhóm 1 25 câu, nhóm 2 25, nhóm 3 35,
nhóm 4 25 (13 không có căn cứ, 12 ngoài phạm vi), nhóm 5 40. Không câu nào chạy lỗi.

Máy: Vast RTX 3090. Card chính ở Utah chạy suốt buổi. Thuê thêm card để chạy song song các
ablation: Phần Lan, Quebec, Illinois. Mọi card chạy cùng image `vllm/vllm-openai:v0.11.0`, cùng
lệnh khởi động, và trước khi dùng đều qua `make llm-check` 4/4 và `make rerank-check` KHỚP.

Mỗi lượt chạy `--workers 4` và nhiều lượt chạy song song trên một card, nên độ trễ không dùng
được. `LLM_TIMEOUT_S=300`.

Tunnel SSH tới card phụ đứt ba lần, làm lượt đang chạy dừng: 5a, 5b, 5c ở Phần Lan, 5c ở Illinois.
- Lượt bị dừng sớm thì chạy lại từ đầu trên card khác.
- Riêng 5c chạy tiếp các câu còn thiếu bằng `--ids` rồi ghép vào cùng file, như lần ghép q5-01 ngày
  17/11. Cấu hình, code và index không đổi giữa các phần.

## Đúng tổng hợp theo nhóm

`đúng tổng hợp`, định nghĩa như `make eval-compare`:
- câu có căn cứ: trả lời và trích trúng nhãn; nhóm 5 cần thêm số đúng.
- câu không có căn cứ: không trả lời.
- câu ngoài phạm vi: từ chối (`refused`).

Các cấu hình (1), (2), (3) chạy `--include-refuse`, nên có số cho 12 câu ngoài phạm vi (D8). Chúng
không có node route nên `từ chối đúng` luôn là 0.

| Cấu hình | File (`baseline/`) | N1 | N2 | N3 | N4 | N5 | Tổng | đúng căn cứ | số đúng N5 | không bịa | từ chối đúng |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| (1) không RAG | `b3-norag-20261122` | 0/25 | 0/25 | 0/35 | 2/25 | 0/40 | 0,013 | 0,000 | 0,475 | 2/13 | 0/12 |
| (2) semantic | `b3-semantic-20261122` | 23/25 | 22/25 | 13/35 | 6/25 | 16/40 | 0,533 | 0,752 | 0,475 | 6/13 | 0/12 |
| (3) cơ sở, lượt 1 | `b3-baseline-r1-20261122` | 23/25 | 23/25 | 14/35 | 1/25 | 13/40 | 0,493 | 0,776 | 0,325 | 1/13 | 0/12 |
| (3) cơ sở, lượt 2 | `b3-baseline-r2-20261122` | 23/25 | 23/25 | 14/35 | 1/25 | 14/40 | 0,500 | 0,776 | 0,350 | 1/13 | 0/12 |
| **(4) agent, lượt 1** | `b3-agent-r1-20261122` | 23/25 | 23/25 | 25/35 | 22/25 | 17/40 | **0,733** | 0,816 | 0,450 | 10/13 | 12/12 |
| **(4) agent, lượt 2** | `b3-agent-r2-20261122` | 23/25 | 23/25 | 25/35 | 22/25 | 17/40 | **0,733** | 0,816 | 0,450 | 10/13 | 12/12 |
| (5a) bỏ CRAG | `b3-agent-5a-nocrag-20261122` | 24/25 | 23/25 | 25/35 | 23/25 | 15/40 | 0,733 | 0,832 | 0,375 | 11/13 | 12/12 |
| (5b) bỏ Self-RAG | `b3-agent-5b-noselfrag-20261122` | 23/25 | 23/25 | 25/35 | 21/25 | 17/40 | 0,727 | 0,824 | 0,475 | 9/13 | 12/12 |
| (5c) bỏ multi-hop | `b3-agent-5c-nomultihop-20261122` | 24/25 | 22/25 | 25/35 | 24/25 | 19/40 | 0,760 | 0,792 | 0,500 | 12/13 | 12/12 |
| (6) bỏ calculate, chỉ N5 | `b3-agent-6-nocalculate-20261122` | — | — | — | — | 8/40 | 0,200 | 0,525 | 0,300 | — | — |
| bỏ bảng trường hợp, chỉ N5 (D7) | `b3-agent-g5-nocalctable-20261122` | — | — | — | — | 10/40 | 0,250 | 0,575 | 0,300 | — | — |

`đúng căn cứ` tính trên 125 câu có căn cứ. `số đúng N5` là tỷ lệ câu nhóm 5 trả lời có con số đúng,
bất kể trích dẫn.

Hai lượt agent khác chữ ở 9 câu nhưng cho cùng điểm ở mọi câu (temperature 0,1, seed 42). Hai lượt
cơ sở khác nhau 1 câu ở nhóm 5.

## So từng câu (`make eval-compare`, McNemar chính xác)

| A so với B | đúng tổng hợp A / B | A thắng / thua / hòa | p | Kết luận |
|---|---|---|---|---|
| agent r1 so với cơ sở r1 | 0,733 / 0,493 | 47 / 11 / 92 | < 0,001 | agent hơn |
| agent r1 so với cơ sở r2 | 0,733 / 0,500 | 46 / 11 / 93 | < 0,001 | agent hơn |
| agent r1 so với (5a) bỏ CRAG | 0,733 / 0,733 | 3 / 3 / 144 | 1,0 | không khác biệt |
| agent r1 so với (5b) bỏ Self-RAG | 0,733 / 0,727 | 2 / 1 / 147 | 1,0 | không khác biệt |
| agent r1 so với (5c) bỏ multi-hop | 0,733 / 0,760 | 4 / 8 / 138 | 0,39 | không khác biệt |
| agent r1 so với (6) bỏ calculate, N5 | 0,425 / 0,200 | 13 / 4 / 23 | 0,049 | agent hơn |
| agent r1 so với bỏ bảng trường hợp, N5 | 0,425 / 0,250 | 11 / 4 / 25 | 0,118 | không khác biệt |

Agent so với cơ sở, theo từng độ đo (lượt 1 với lượt 1):
- **đúng căn cứ:** 0,816 / 0,776, p = 0,42.
- **số đúng nhóm 5:** 0,450 / 0,325, p = 0,36.
- **không bịa:** 10/13 / 1/13, p = 0,004.
- **từ chối đúng:** 12/12 / 0/12.

Phần hơn của agent đến từ:
- nhóm 3, hiệu lực theo thời điểm: 25 so với 14 câu;
- nhóm 4, không trả lời câu không có căn cứ hoặc ngoài phạm vi: 22 so với 1.

Ở nhóm 1–2, hai bên ngang nhau.

## Nhận xét

- Ba kỹ thuật CRAG, Self-RAG, multi-hop khi bỏ riêng từng cái đều không làm điểm tổng tụt có ý
  nghĩa trên batch 3. Bỏ multi-hop còn cao hơn bản đầy đủ: 0,760 so với 0,733, thắng 8 thua 4, p = 0,39,
  chưa có ý nghĩa. Chênh lệch này nằm trong mức nhiễu, không đủ để kết luận multi-hop có hại. Nhóm 3 và nhóm 4 giữ nguyên khi bỏ từng kỹ thuật, nên phần hơn so với cơ sở
  đến từ phần còn lại của graph: route, `as_of` và `filter_validity`, `verify_citations`, đường
  `no_basis`.
- Nhóm 5 vẫn là chỗ yếu: 17/40. Tool `calculate` có đóng góp đo được (17 so với 8, p = 0,049). Bảng
  trường hợp tăng 17 so với 10 nhưng chưa có ý nghĩa thống kê (p = 0,12), nên chưa đủ làm bằng chứng
  cho câu "nhờ bảng trường hợp" ở mục 5.1 đề cương.
- Ở bản cơ sở, semantic (0,533) nhỉnh hơn hybrid + rerank (0,49–0,50). Nguyên nhân chủ yếu là nhóm 4:
  semantic trả lời bừa ít hơn (6/25 so với 1/25 đúng). Truy xuất thuần thì hybrid vẫn hơn, xem bảng
  dưới.
- Không RAG gần như không trích được căn cứ đúng (0/125). Đổi lại, con số ở nhóm 5 đúng 19/40
  (0,475), cao hơn bản cơ sở. Các câu tính toán phổ biến mô hình đã thuộc công thức, nhưng không chỉ
  ra được căn cứ.

## Truy xuất trên batch 3 (`retrieval/batch3-20261122/`)

125 câu có nhãn điều khoản:

| Cấu hình | R@1 | R@3 | R@5 | R@8 | MRR | nDCG@5 |
|---|---:|---:|---:|---:|---:|---:|
| semantic | 0,391 | 0,595 | 0,689 | 0,788 | 0,647 | 0,605 |
| hybrid không rerank | 0,440 | 0,635 | 0,684 | 0,756 | 0,684 | 0,636 |
| hybrid + rerank | 0,449 | 0,663 | 0,756 | 0,812 | 0,695 | 0,673 |

## HITL (D4, `baseline/agent-hitl-20261122-v11.jsonl`)

14 câu `questions_hitl.jsonl`, HITL bật, tự trả lời câu hỏi lại theo bảng:
- outcome: 13 `answered`, 1 `no_basis`;
- 12/14 trúng nhãn;
- agent hỏi lại 2 lần.

## Các phép đo khác trong buổi

- **Sparse có/không IDF (D6, dev 42 câu, `retrieval/idf-{on,off}-20261122/`):**
  - hybrid + rerank: R@5 0,837 / 0,837, MRR 0,951 / 0,952;
  - không rerank: R@5 0,790 (có IDF) / 0,833.
  - Không khác biệt ở cấu hình đang dùng, giữ IDF.
- **Soát lỗi trước khi đóng băng (B):** xem `freeze-20261122.md`.

## Judge (Jev)

Đã chấm 72 câu của agent lượt 1 rồi API trả `HTTP 402 Insufficient credits`. Các câu còn lại của
agent r1 và cả cơ sở r1, agent r2, cơ sở r2 chưa chấm.

Khi tài khoản Jev có credit, chạy lại cùng lệnh để chấm tiếp. Lệnh chỉ hỏi lại câu có lỗi.

```bash
make eval-answers ARGS="score --file docs/results/baseline/b3-agent-r1-20261122.jsonl --questions data/testset/questions_batch3.jsonl --split all"
# lặp lại với b3-baseline-r1, b3-agent-r2, b3-baseline-r2; rồi
make eval-answers ARGS="compare --a docs/results/baseline/b3-agent-r1-20261122.jsonl --b docs/results/baseline/b3-baseline-r1-20261122.jsonl"
```

Số liệu chính của báo cáo là các độ đo tất định ở trên; judge chỉ bổ trợ (deviation #79).

## Chi phí GPU (D9)

Ước tính theo giờ thuê × giá:

| Card | Thời gian | Giá | Thành tiền |
|---|---|---|---|
| Utah | 19:05–23:27, khoảng 4,4 giờ | 0,222 USD/giờ | ≈ 0,97 USD |
| Phần Lan | khoảng 1,4 giờ | 0,189 USD/giờ | ≈ 0,26 USD |
| Quebec | khoảng 0,7 giờ | 0,23 USD/giờ | ≈ 0,16 USD |
| Illinois | khoảng 0,5 giờ | 0,269 USD/giờ | ≈ 0,13 USD |
| **Tổng buổi** | | | **≈ 1,5 USD** |

## Phân tích câu sai và hướng cải thiện (chờ người dùng quyết)

40 câu agent lượt 1 sai trên batch 3, theo nguyên nhân:

| Nhóm | Câu sai | Nguyên nhân |
|---|---:|---|
| 5 tính toán | 23 | 13 có căn cứ đúng nhưng bảng trường hợp bị giữ (`withheld`) nên không ra số; 5 hỏi lại (HITL tắt nên tính sai); 3 trích sai căn cứ; 1 `no_basis`; 1 số sai khi không có bảng |
| 3 hiệu lực | 10 | 6 trích sai văn bản/Điều, 4 `no_basis` |
| 4 không căn cứ | 3 | trả lời bừa |
| 1–2 | 4 | 3 trích sai căn cứ, 1 `no_basis` |

**Điểm nghẽn lớn nhất là phép kiểm bảng trường hợp của #149** (deviation #83).
- Trên bộ soát lỗi, tỷ lệ bảng bị giữ tăng từ 10/33 lên 19/33 sau khi thêm các phép kiểm "mọi số trong câu hỏi phải nằm trong quote của một dữ kiện" và "biến điều kiện phải được khai báo".
- Các phép kiểm này chặn cả những câu mô hình tính đúng.
- Nới đúng chỗ thì ước lấy lại 5–10 câu. Ví dụ: khi bảng bị giữ mà căn cứ đúng thì quay về đường `calculate` thường, thay vì không trả lời con số. Đây chỉ là ước lượng, chưa đo.

**Độ trễ.**
- Agent cần trung vị khoảng 55 giây mỗi câu, bản cơ sở khoảng 23 giây.
- Bỏ CRAG, Self-RAG hay multi-hop đều không làm mất điểm trên batch 3, nên có thể bỏ bớt bước để nhanh hơn.

**Ba hướng để người dùng chọn:**
1. Giữ số này làm kết quả chính thức; phân tích trên vào phần hạn chế và hướng phát triển.
2. Mở một vòng sửa có giới hạn: nới phép kiểm bảng, bỏ bớt bước không mang điểm.
   - Soát và sửa chỉ trên dev + test cũ, không nhìn câu batch 3.
   - Đo lại batch 3 một lần, ghi rõ là lượt thứ hai sau đóng băng, giữ cả số lượt này.
   - Ước tốn 1 buổi sửa và 1–1,5 giờ GPU.
3. Sửa như hướng 2 nhưng đo trên một bộ held-out mới.
