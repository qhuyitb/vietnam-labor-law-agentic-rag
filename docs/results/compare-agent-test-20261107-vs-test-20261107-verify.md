# So từng câu: `agent-test-20261107` (A) với `test-20261107-verify` (B)

Split: `test` · 119 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 29 | 0.897 | 0.931 | -0.034 | [-0.103, +0.000] | 0/1/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 29 | 0.828 | 0.414 | +0.414 | [+0.207, +0.621] | 13/1/15 | 0.002 | agent-test-20261107 hơn |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 8 | 1.000 | 0.500 | +0.500 | [+0.125, +0.875] | 4/0/4 | 0.125 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 25 | 0.320 | 0.320 | +0.000 | [-0.200, +0.200] | 4/4/17 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 119 | 0.782 | 0.655 | +0.126 | [+0.042, +0.210] | 21/6/92 | 0.006 | agent-test-20261107 hơn |
| đúng căn cứ | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 29 | 0.897 | 0.931 | -0.034 | [-0.103, +0.000] | 0/1/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 29 | 0.828 | 0.414 | +0.414 | [+0.207, +0.621] | 13/1/15 | 0.002 | agent-test-20261107 hơn |
| đúng căn cứ | tính toán | 25 | 0.680 | 0.880 | -0.200 | [-0.440, +0.040] | 2/7/16 | 0.180 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 111 | 0.847 | 0.793 | +0.054 | [-0.027, +0.135] | 15/9/87 | 0.307 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 29 | 0.931 | 0.966 | -0.034 | [-0.172, +0.069] | 1/2/26 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 29 | 0.862 | 0.414 | +0.448 | [+0.276, +0.621] | 13/0/16 | 0.000 | agent-test-20261107 hơn |
| không trả lời sai | tính toán | 25 | 0.840 | 0.880 | -0.040 | [-0.240, +0.160] | 3/4/18 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 111 | 0.901 | 0.802 | +0.099 | [+0.018, +0.180] | 17/6/88 | 0.035 | agent-test-20261107 hơn |
| recall trích dẫn | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 29 | 0.546 | 0.586 | -0.040 | [-0.121, +0.034] | 2/4/23 | 0.688 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 29 | 0.810 | 0.345 | +0.466 | [+0.276, +0.655] | 15/1/13 | 0.001 | agent-test-20261107 hơn |
| recall trích dẫn | tính toán | 25 | 0.500 | 0.593 | -0.093 | [-0.273, +0.087] | 5/9/11 | 0.424 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 111 | 0.710 | 0.620 | +0.090 | [+0.014, +0.170] | 22/14/75 | 0.243 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 25 | 0.360 | 0.360 | +0.000 | [-0.200, +0.200] | 4/4/17 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 25 | 0.360 | 0.360 | +0.000 | [-0.200, +0.200] | 4/4/17 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 8 | 1.000 | 0.500 | +0.500 | [+0.125, +0.875] | 4/0/4 | 0.125 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 8 | 1.000 | 0.500 | +0.500 | [+0.125, +0.875] | 4/0/4 | 0.125 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q3-01, q3-02, q3-03, q3-04, q3-05, q3-07, q3-11, q3-13, q3-19, q3-25, q3-26, q3-27, q3-30, q4-18, q4-19, q4-20, q4-22, q5-06, q5-14, q5-24, q5-26.

Câu A thua ở `đúng tổng hợp`: q2-24, q3-31, q5-13, q5-15, q5-16, q5-29.

Chỉ có ở A (không so): q4-01, q4-03, q4-04, q4-10, q4-11, q4-12, q4-13, q4-14, q4-15, q4-16.

