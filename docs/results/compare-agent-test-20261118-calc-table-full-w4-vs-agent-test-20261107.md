# So từng câu: `agent-test-20261118-calc-table-full-w4` (A) với `agent-test-20261107` (B)

Split: `test` · 129 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 29 | 0.793 | 0.897 | -0.103 | [-0.207, +0.000] | 0/3/26 | 0.250 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 29 | 0.862 | 0.828 | +0.034 | [+0.000, +0.103] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 18 | 0.944 | 1.000 | -0.056 | [-0.167, +0.000] | 0/1/17 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 25 | 0.600 | 0.320 | +0.280 | [+0.080, +0.480] | 8/1/16 | 0.039 | agent-test-20261118-calc-table-full-w4 hơn |
| đúng tổng hợp | Tổng | 129 | 0.829 | 0.798 | +0.031 | [-0.023, +0.085] | 9/5/115 | 0.424 | không khác biệt có ý nghĩa |
| đúng căn cứ | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 29 | 0.793 | 0.897 | -0.103 | [-0.207, +0.000] | 0/3/26 | 0.250 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 29 | 0.862 | 0.828 | +0.034 | [+0.000, +0.103] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tính toán | 25 | 0.800 | 0.680 | +0.120 | [-0.120, +0.360] | 6/3/16 | 0.508 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 111 | 0.856 | 0.847 | +0.009 | [-0.054, +0.072] | 7/6/98 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 29 | 0.828 | 0.931 | -0.103 | [-0.241, +0.034] | 1/4/24 | 0.375 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 29 | 0.897 | 0.862 | +0.034 | [+0.000, +0.103] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tính toán | 25 | 0.840 | 0.840 | +0.000 | [-0.200, +0.240] | 4/4/17 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 111 | 0.883 | 0.901 | -0.018 | [-0.081, +0.045] | 6/8/97 | 0.791 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 29 | 0.500 | 0.546 | -0.046 | [-0.167, +0.063] | 3/4/22 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 29 | 0.828 | 0.810 | +0.017 | [+0.000, +0.052] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 25 | 0.513 | 0.500 | +0.013 | [-0.160, +0.180] | 7/6/12 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 111 | 0.706 | 0.710 | -0.005 | [-0.054, +0.045] | 11/10/90 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 25 | 0.640 | 0.360 | +0.280 | [+0.080, +0.480] | 8/1/16 | 0.039 | agent-test-20261118-calc-table-full-w4 hơn |
| số đúng | Tổng | 25 | 0.640 | 0.360 | +0.280 | [+0.080, +0.480] | 8/1/16 | 0.039 | agent-test-20261118-calc-table-full-w4 hơn |
| không bịa | ngoài phạm vi / không căn cứ | 8 | 0.875 | 1.000 | -0.125 | [-0.375, +0.000] | 0/1/7 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 8 | 0.875 | 1.000 | -0.125 | [-0.375, +0.000] | 0/1/7 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q3-20, q5-03, q5-05, q5-15, q5-16, q5-20, q5-23, q5-25, q5-29.

Câu A thua ở `đúng tổng hợp`: q2-11, q2-29, q2-39, q4-22, q5-27.

