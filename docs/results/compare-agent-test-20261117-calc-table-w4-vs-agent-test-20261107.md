# So từng câu: `agent-test-20261117-calc-table-w4` (A) với `agent-test-20261107` (B)

Split: `test` · 129 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 29 | 0.828 | 0.897 | -0.069 | [-0.172, +0.000] | 0/2/27 | 0.500 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 29 | 0.828 | 0.828 | +0.000 | [-0.103, +0.103] | 1/1/27 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 18 | 0.944 | 1.000 | -0.056 | [-0.167, +0.000] | 0/1/17 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 25 | 0.640 | 0.320 | +0.320 | [+0.040, +0.560] | 11/3/11 | 0.057 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 129 | 0.837 | 0.798 | +0.039 | [-0.031, +0.101] | 12/7/110 | 0.359 | không khác biệt có ý nghĩa |
| đúng căn cứ | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 29 | 0.828 | 0.897 | -0.069 | [-0.172, +0.000] | 0/2/27 | 0.500 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 29 | 0.828 | 0.828 | +0.000 | [-0.103, +0.103] | 1/1/27 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tính toán | 25 | 0.840 | 0.680 | +0.160 | [-0.080, +0.400] | 7/3/15 | 0.344 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 111 | 0.865 | 0.847 | +0.018 | [-0.045, +0.081] | 8/6/97 | 0.791 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 29 | 0.828 | 0.931 | -0.103 | [-0.207, +0.000] | 0/3/26 | 0.250 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 29 | 0.862 | 0.862 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tính toán | 25 | 0.960 | 0.840 | +0.120 | [-0.040, +0.280] | 4/1/20 | 0.375 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 111 | 0.901 | 0.901 | +0.000 | [-0.054, +0.045] | 4/4/103 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 29 | 0.546 | 0.546 | +0.000 | [-0.098, +0.092] | 4/3/22 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 29 | 0.810 | 0.810 | +0.000 | [-0.103, +0.103] | 1/1/27 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 25 | 0.573 | 0.500 | +0.073 | [-0.060, +0.200] | 8/4/13 | 0.388 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 111 | 0.727 | 0.710 | +0.017 | [-0.030, +0.063] | 13/8/90 | 0.383 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 25 | 0.640 | 0.360 | +0.280 | [+0.000, +0.520] | 10/3/12 | 0.092 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 25 | 0.640 | 0.360 | +0.280 | [+0.000, +0.520] | 10/3/12 | 0.092 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 8 | 0.875 | 1.000 | -0.125 | [-0.375, +0.000] | 0/1/7 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 8 | 0.875 | 1.000 | -0.125 | [-0.375, +0.000] | 0/1/7 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q3-31, q5-03, q5-04, q5-05, q5-07, q5-11, q5-15, q5-16, q5-18, q5-20, q5-25, q5-29.

Câu A thua ở `đúng tổng hợp`: q2-29, q2-39, q3-16, q4-22, q5-24, q5-26, q5-27.

