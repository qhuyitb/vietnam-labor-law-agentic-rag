# So từng câu: `agent-test-20261118-calc-table-full-w4` (A) với `agent-test-20261107-r2-w4` (B)

Split: `test` · 129 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 29 | 0.793 | 0.828 | -0.034 | [-0.172, +0.069] | 1/2/26 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 29 | 0.862 | 0.828 | +0.034 | [+0.000, +0.103] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 18 | 0.944 | 1.000 | -0.056 | [-0.167, +0.000] | 0/1/17 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 25 | 0.600 | 0.360 | +0.240 | [+0.040, +0.440] | 7/1/17 | 0.070 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 129 | 0.829 | 0.791 | +0.039 | [-0.016, +0.093] | 9/4/116 | 0.267 | không khác biệt có ý nghĩa |
| đúng căn cứ | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 29 | 0.793 | 0.828 | -0.034 | [-0.172, +0.069] | 1/2/26 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 29 | 0.862 | 0.828 | +0.034 | [+0.000, +0.103] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tính toán | 25 | 0.800 | 0.800 | +0.000 | [-0.240, +0.240] | 5/5/15 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 111 | 0.856 | 0.856 | +0.000 | [-0.063, +0.063] | 7/7/97 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 29 | 0.828 | 0.862 | -0.034 | [-0.172, +0.069] | 1/2/26 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 29 | 0.897 | 0.862 | +0.034 | [+0.000, +0.103] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tính toán | 25 | 0.840 | 0.880 | -0.040 | [-0.240, +0.160] | 3/4/18 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 111 | 0.883 | 0.892 | -0.009 | [-0.072, +0.054] | 5/6/100 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 29 | 0.500 | 0.500 | +0.000 | [-0.121, +0.109] | 4/3/22 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 29 | 0.828 | 0.810 | +0.017 | [+0.000, +0.052] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 25 | 0.513 | 0.553 | -0.040 | [-0.200, +0.120] | 5/7/13 | 0.774 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 111 | 0.706 | 0.710 | -0.005 | [-0.054, +0.045] | 10/10/91 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 25 | 0.640 | 0.400 | +0.240 | [+0.040, +0.440] | 7/1/17 | 0.070 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 25 | 0.640 | 0.400 | +0.240 | [+0.040, +0.440] | 7/1/17 | 0.070 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 8 | 0.875 | 1.000 | -0.125 | [-0.375, +0.000] | 0/1/7 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 8 | 0.875 | 1.000 | -0.125 | [-0.375, +0.000] | 0/1/7 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q2-45, q3-20, q5-03, q5-05, q5-15, q5-16, q5-23, q5-25, q5-29.

Câu A thua ở `đúng tổng hợp`: q2-11, q2-39, q4-22, q5-27.

