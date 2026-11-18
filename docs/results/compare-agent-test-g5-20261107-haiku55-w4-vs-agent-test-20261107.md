# So từng câu: `agent-test-g5-20261107-haiku55-w4` (A) với `agent-test-20261107` (B)

Split: `test` · 25 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tính toán | 25 | 0.920 | 0.320 | +0.600 | [+0.400, +0.800] | 15/0/10 | 0.000 | agent-test-g5-20261107-haiku55-w4 hơn |
| đúng tổng hợp | Tổng | 25 | 0.920 | 0.320 | +0.600 | [+0.400, +0.800] | 15/0/10 | 0.000 | agent-test-g5-20261107-haiku55-w4 hơn |
| đúng căn cứ | tính toán | 25 | 0.960 | 0.680 | +0.280 | [+0.080, +0.480] | 8/1/16 | 0.039 | agent-test-g5-20261107-haiku55-w4 hơn |
| đúng căn cứ | Tổng | 25 | 0.960 | 0.680 | +0.280 | [+0.080, +0.480] | 8/1/16 | 0.039 | agent-test-g5-20261107-haiku55-w4 hơn |
| không trả lời sai | tính toán | 25 | 1.000 | 0.840 | +0.160 | [+0.040, +0.320] | 4/0/21 | 0.125 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 25 | 1.000 | 0.840 | +0.160 | [+0.040, +0.320] | 4/0/21 | 0.125 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 25 | 0.767 | 0.500 | +0.267 | [+0.100, +0.440] | 11/2/12 | 0.022 | agent-test-g5-20261107-haiku55-w4 hơn |
| recall trích dẫn | Tổng | 25 | 0.767 | 0.500 | +0.267 | [+0.100, +0.440] | 11/2/12 | 0.022 | agent-test-g5-20261107-haiku55-w4 hơn |
| số đúng | tính toán | 25 | 0.920 | 0.360 | +0.560 | [+0.360, +0.760] | 14/0/11 | 0.000 | agent-test-g5-20261107-haiku55-w4 hơn |
| số đúng | Tổng | 25 | 0.920 | 0.360 | +0.560 | [+0.360, +0.760] | 14/0/11 | 0.000 | agent-test-g5-20261107-haiku55-w4 hơn |

Câu A thắng ở `đúng tổng hợp`: q5-03, q5-04, q5-07, q5-11, q5-13, q5-15, q5-16, q5-18, q5-19, q5-20, q5-23, q5-25, q5-29, q5-31, q5-32.

Câu A thua ở `đúng tổng hợp`: không.

Chỉ có ở B (không so): q1-03, q1-04, q1-05, q1-07, q1-08, q1-10, q1-11, q1-12, q1-13, q1-14, q1-15, q1-17, q1-18, q1-20, q1-21, q1-22, q1-23, q1-24, q1-26, q1-27, q1-29, q1-31, q1-32, q1-33, q1-37, q1-38, q1-39, q1-40, q2-03, q2-04, q2-06, q2-07, q2-08, q2-09, q2-11, q2-12, q2-15, q2-17, q2-19, q2-22, q2-24, q2-26, q2-27, q2-29, q2-30, q2-32, q2-33, q2-34, q2-35, q2-37, q2-39, q2-40, q2-42, q2-43, q2-44, q2-45, q2-46, q3-01, q3-02, q3-03, q3-04, q3-05, q3-07, q3-08, q3-09, q3-11, q3-13, q3-14, q3-15, q3-16, q3-17, q3-19, q3-20, q3-23, q3-24, q3-25, q3-26, q3-27, q3-28, q3-29, q3-30, q3-31, q3-32, q3-33, q3-34, q3-35, q4-01, q4-03, q4-04, q4-06, q4-07, q4-10, q4-11, q4-12, q4-13, q4-14, q4-15, q4-16, q4-18, q4-19, q4-20, q4-22, q4-23, q4-24.

