# Đo lặp trên tập kiểm thử cân bằng (07–08/12/2026)

Agent đầy đủ đúng **81,6% ± 1,4**, RAG một lần đúng **54,4% ± 0,8** (5 lượt, 150 câu kiểm thử, mỗi nhóm
30 câu). Agent hơn ở cả 5 lượt, p < 0,001 mỗi lượt.

## Điều kiện đo

- Code agent, truy xuất và tool như `main` `5ceb987` (chạy ở `f575559`), kho `2026-12-06-v2` (33.325
  point), Qwen3-14B-AWQ và reranker trên vLLM 0.11.0, RTX 3090, 4 câu song song. Tắt HITL, cache, Langfuse.
- Lượt 1 (seed 42) là lượt 06/12 (`cv-20261206-final.md`), chỉ lấy các câu thuộc tập cân bằng. Lượt 2–5
  dùng seed 43–46. Các cấu hình còn lại chạy một lượt, seed 42. "Bỏ calculate" và "Bỏ thẻ công thức" chỉ
  chạy nhóm 5.
- Tập cân bằng (`data/testset/balanced_split.json`): chọn ngẫu nhiên một lần bằng seed 42, không dựa vào
  kết quả chấm, 30 câu mỗi nhóm từ 197 câu kiểm thử (đợt 3 và đợt 4) và 25 câu mỗi nhóm từ 178 câu phát
  triển. Việc chọn làm **sau** lượt 06/12. Trên đủ 197 câu, lượt 06/12 cho agent 81,2%, RAG một lần 49,7%.

## Đọc kết quả

- **Nhiễu giữa các lượt nhỏ**: agent đúng 119–124 trên 150 câu, RAG một lần 80–83. Nhóm 3 và 5 dao động
  nhiều nhất (± 5 điểm).
- **Agent hơn ở nhóm 3, 4, 5**; nhóm 1 và 2 hai bên gần nhau (nhóm 2 RAG một lần cao hơn 3,3 điểm).
- **Thẻ công thức và `calculate` có ích ở nhóm 5**: so với lượt 1 của agent (18/30), bỏ thẻ còn 12/30
  (p = 0,031), bỏ `calculate` còn 10/30 (p = 0,039). Chỉ 30 câu, một lượt, p chưa hiệu chỉnh cho nhiều phép so.
- **Chưa thấy đóng góp có ý nghĩa của riêng CRAG, Self-RAG, multi-hop** (p = 0,219; 0,062; 0,344). Bỏ
  multi-hop được 128/150, cao hơn mọi lượt của agent đầy đủ, nhưng mới đo một lượt.
- **Chỉ semantic ngang RAG một lần** (83/150 so với 80–83/150): hybrid và rerank không làm tăng điểm cuối
  của RAG một lần trên tập này.

## Giới hạn

- Nhóm đã xem kết quả 150 câu đợt 3 sau lần đo 22/11, nên điểm có thể lạc quan. Lần đo đầu trên đợt 3 là
  73,3% (`agent-eval-20261122-batch3.md`).
- Độ lệch chuẩn giữa các lượt đo nhiễu của mô hình, không đo độ bất định do chọn câu hỏi; phần đó xem KTC 95%.

# Tập kiểm thử (150 câu)

## Đúng tổng hợp (%)

Trung bình ± độ lệch chuẩn giữa các lượt; cấu hình chạy một lượt thì chỉ có tỷ lệ. KTC 95% là bootstrap theo câu (10.000 lần) trên điểm trung bình của từng câu qua các lượt.

| Cấu hình | Số lượt | Tất cả (150) | 1. tra cứu trực tiếp (30) | 2. nhiều bước (30) | 3. hiệu lực (30) | 4. ngoài phạm vi / không căn cứ (30) | 5. tính toán (30) | KTC 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Agent đầy đủ | 5 | 81.6 ± 1.4 | 93.3 ± 0.0 | 90.0 ± 0.0 | 70.0 ± 5.3 | 95.3 ± 1.8 | 59.3 ± 4.9 | 75.5–87.2 |
| RAG một lần | 5 | 54.4 ± 0.8 | 88.7 ± 1.8 | 93.3 ± 0.0 | 40.7 ± 1.5 | 10.7 ± 2.8 | 38.7 ± 1.8 | 46.8–62.4 |
| Bỏ CRAG | 1 | 80.0 | 93.3 | 90.0 | 73.3 | 86.7 | 56.7 | 73.3–86.0 |
| Bỏ Self-RAG | 1 | 79.3 | 93.3 | 90.0 | 73.3 | 83.3 | 56.7 | 72.7–86.0 |
| Bỏ multi-hop | 1 | 85.3 | 93.3 | 90.0 | 76.7 | 93.3 | 73.3 | 79.3–90.7 |
| Bỏ calculate | 1 | – | – | – | – | – | 33.3 | 16.7–50.0 |
| Bỏ thẻ công thức | 1 | – | – | – | – | – | 40.0 | 23.3–56.7 |
| Chỉ semantic | 1 | 55.3 | 90.0 | 90.0 | 40.0 | 20.0 | 36.7 | 47.3–63.3 |
| Không RAG | 1 | 4.7 | 3.3 | 0.0 | 0.0 | 20.0 | 0.0 | 1.3–8.0 |

## Độ đo khác (%)

| Cấu hình | đúng căn cứ | không trả lời sai | recall trích dẫn | số đúng | không bịa | không trả lời câu ngoài phạm vi | từ chối đúng |
|---|---:|---:|---:|---:|---:|---:|---:|
| Agent đầy đủ | 83.3 ± 2.4 | 89.0 ± 1.1 | 67.8 ± 1.8 | 60.7 ± 4.3 | 96.4 ± 5.0 | 100.0 ± 0.0 | 94.7 ± 0.0 |
| RAG một lần | 79.7 ± 0.7 | 80.5 ± 0.7 | 65.6 ± 0.8 | 38.7 ± 1.8 | 29.1 ± 7.6 | 42.1 ± 3.7 | 0.0 ± 0.0 |
| Bỏ CRAG | 85.0 | 90.0 | 68.9 | 60.0 | 72.7 | 100.0 | 94.7 |
| Bỏ Self-RAG | 85.0 | 89.2 | 69.3 | 60.0 | 63.6 | 100.0 | 94.7 |
| Bỏ multi-hop | 85.0 | 89.2 | 69.7 | 76.7 | 90.9 | 100.0 | 94.7 |
| Bỏ calculate | – | – | – | 40.0 | – | – | – |
| Bỏ thẻ công thức | – | – | – | 43.3 | – | – | – |
| Chỉ semantic | 76.7 | 77.5 | 62.1 | 46.7 | 54.5 | 63.2 | 0.0 |
| Không RAG | 0.8 | 3.3 | 0.8 | 43.3 | 54.5 | 57.9 | 0.0 |

## Từng lượt (đúng tổng hợp, số câu đúng)

| Cấu hình | Các lượt |
|---|---|
| Agent đầy đủ | 124/150, 124/150, 122/150, 119/150, 123/150 |
| RAG một lần | 80/150, 82/150, 83/150, 81/150, 82/150 |
| Bỏ CRAG | 120/150 |
| Bỏ Self-RAG | 119/150 |
| Bỏ multi-hop | 128/150 |
| Bỏ calculate | 10/30 |
| Bỏ thẻ công thức | 12/30 |
| Chỉ semantic | 83/150 |
| Không RAG | 7/150 |

## So theo cặp câu với Agent đầy đủ

Lượt thứ i so với lượt thứ i của Agent đầy đủ, trên các câu cả hai cùng chạy. Thắng là câu Agent đầy đủ đúng mà cấu hình kia sai. p là McNemar chính xác hai phía, chưa hiệu chỉnh cho nhiều phép so.

| Cấu hình | Lượt | Agent đầy đủ thắng / thua / hòa | p |
|---|---:|---:|---:|
| RAG một lần | 1 | 50 / 6 / 94 | < 0,001 |
| RAG một lần | 2 | 48 / 6 / 96 | < 0,001 |
| RAG một lần | 3 | 46 / 7 / 97 | < 0,001 |
| RAG một lần | 4 | 45 / 7 / 98 | < 0,001 |
| RAG một lần | 5 | 47 / 6 / 97 | < 0,001 |
| Bỏ CRAG | 1 | 5 / 1 / 144 | 0.219 |
| Bỏ Self-RAG | 1 | 5 / 0 / 145 | 0.062 |
| Bỏ multi-hop | 1 | 3 / 7 / 140 | 0.344 |
| Bỏ calculate | 1 | 10 / 2 / 18 | 0.039 |
| Bỏ thẻ công thức | 1 | 6 / 0 / 24 | 0.031 |
| Chỉ semantic | 1 | 50 / 9 / 91 | < 0,001 |
| Không RAG | 1 | 118 / 1 / 31 | < 0,001 |

# Tập phát triển (125 câu, một lượt 06/12, chỉ để tham khảo)

## Đúng tổng hợp (%)

Trung bình ± độ lệch chuẩn giữa các lượt; cấu hình chạy một lượt thì chỉ có tỷ lệ. KTC 95% là bootstrap theo câu (10.000 lần) trên điểm trung bình của từng câu qua các lượt.

| Cấu hình | Số lượt | Tất cả (125) | 1. tra cứu trực tiếp (25) | 2. nhiều bước (25) | 3. hiệu lực (25) | 4. ngoài phạm vi / không căn cứ (25) | 5. tính toán (25) | KTC 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Agent đầy đủ | 1 | 92.0 | 92.0 | 96.0 | 96.0 | 92.0 | 84.0 | 87.2–96.8 |
| RAG một lần | 1 | 57.6 | 88.0 | 96.0 | 44.0 | 28.0 | 32.0 | 48.8–66.4 |

## Độ đo khác (%)

| Cấu hình | đúng căn cứ | không trả lời sai | recall trích dẫn | số đúng | không bịa | không trả lời câu ngoài phạm vi | từ chối đúng |
|---|---:|---:|---:|---:|---:|---:|---:|
| Agent đầy đủ | 96.0 | 97.0 | 75.0 | 84.0 | 84.6 | 100.0 | 100.0 |
| RAG một lần | 80.0 | 80.0 | 63.2 | 32.0 | 53.8 | 50.0 | 0.0 |

## Từng lượt (đúng tổng hợp, số câu đúng)

| Cấu hình | Các lượt |
|---|---|
| Agent đầy đủ | 115/125 |
| RAG một lần | 72/125 |

## So theo cặp câu với Agent đầy đủ

Lượt thứ i so với lượt thứ i của Agent đầy đủ, trên các câu cả hai cùng chạy. Thắng là câu Agent đầy đủ đúng mà cấu hình kia sai. p là McNemar chính xác hai phía, chưa hiệu chỉnh cho nhiều phép so.

| Cấu hình | Lượt | Agent đầy đủ thắng / thua / hòa | p |
|---|---:|---:|---:|
| RAG một lần | 1 | 45 / 2 / 78 | < 0,001 |

