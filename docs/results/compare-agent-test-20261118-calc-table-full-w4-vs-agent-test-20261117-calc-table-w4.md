# So từng câu: `agent-test-20261118-calc-table-full-w4` (A) với `agent-test-20261117-calc-table-w4` (B)

Split: `test` · 129 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 29 | 0.793 | 0.828 | -0.034 | [-0.103, +0.000] | 0/1/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 29 | 0.862 | 0.828 | +0.034 | [-0.069, +0.172] | 2/1/26 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 18 | 0.944 | 0.944 | +0.000 | [+0.000, +0.000] | 0/0/18 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 25 | 0.600 | 0.640 | -0.040 | [-0.240, +0.160] | 3/4/18 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 129 | 0.829 | 0.837 | -0.008 | [-0.062, +0.047] | 5/6/118 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 29 | 0.793 | 0.828 | -0.034 | [-0.103, +0.000] | 0/1/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 29 | 0.862 | 0.828 | +0.034 | [-0.069, +0.172] | 2/1/26 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tính toán | 25 | 0.800 | 0.840 | -0.040 | [-0.240, +0.160] | 3/4/18 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 111 | 0.856 | 0.865 | -0.009 | [-0.072, +0.054] | 5/6/100 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 29 | 0.828 | 0.828 | +0.000 | [-0.103, +0.103] | 1/1/27 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 29 | 0.897 | 0.862 | +0.034 | [+0.000, +0.103] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tính toán | 25 | 0.840 | 0.960 | -0.120 | [-0.240, +0.000] | 0/3/22 | 0.250 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 111 | 0.883 | 0.901 | -0.018 | [-0.063, +0.027] | 2/4/105 | 0.688 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 29 | 0.500 | 0.546 | -0.046 | [-0.138, +0.029] | 1/3/25 | 0.625 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 29 | 0.828 | 0.810 | +0.017 | [-0.086, +0.121] | 2/1/26 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 25 | 0.513 | 0.573 | -0.060 | [-0.220, +0.100] | 3/5/17 | 0.727 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 111 | 0.706 | 0.727 | -0.021 | [-0.072, +0.029] | 6/9/96 | 0.607 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 25 | 0.640 | 0.640 | +0.000 | [-0.200, +0.200] | 3/3/19 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 25 | 0.640 | 0.640 | +0.000 | [-0.200, +0.200] | 3/3/19 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 8 | 0.875 | 0.875 | +0.000 | [+0.000, +0.000] | 0/0/8 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 8 | 0.875 | 0.875 | +0.000 | [+0.000, +0.000] | 0/0/8 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q3-16, q3-20, q5-23, q5-24, q5-26.

Câu A thua ở `đúng tổng hợp`: q2-11, q3-31, q5-04, q5-07, q5-11, q5-18.

