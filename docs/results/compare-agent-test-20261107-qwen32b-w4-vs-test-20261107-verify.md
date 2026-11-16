# So từng câu: `agent-test-20261107-qwen32b-w4` (A) với `test-20261107-verify` (B)

Split: `test` · 119 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 28 | 0.893 | 0.964 | -0.071 | [-0.179, +0.000] | 0/2/26 | 0.500 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 29 | 0.862 | 0.931 | -0.069 | [-0.172, +0.000] | 0/2/27 | 0.500 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 29 | 0.862 | 0.414 | +0.448 | [+0.276, +0.621] | 13/0/16 | 0.000 | agent-test-20261107-qwen32b-w4 hơn |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 8 | 1.000 | 0.500 | +0.500 | [+0.125, +0.875] | 4/0/4 | 0.125 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 25 | 0.600 | 0.320 | +0.280 | [+0.040, +0.520] | 9/2/14 | 0.065 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 119 | 0.824 | 0.655 | +0.168 | [+0.084, +0.261] | 26/6/87 | 0.001 | agent-test-20261107-qwen32b-w4 hơn |
| đúng căn cứ | tra cứu trực tiếp | 28 | 0.893 | 0.964 | -0.071 | [-0.179, +0.000] | 0/2/26 | 0.500 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 29 | 0.862 | 0.931 | -0.069 | [-0.172, +0.000] | 0/2/27 | 0.500 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 29 | 0.862 | 0.414 | +0.448 | [+0.276, +0.621] | 13/0/16 | 0.000 | agent-test-20261107-qwen32b-w4 hơn |
| đúng căn cứ | tính toán | 25 | 0.840 | 0.880 | -0.040 | [-0.200, +0.120] | 2/3/20 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 111 | 0.865 | 0.793 | +0.072 | [-0.009, +0.153] | 15/7/89 | 0.134 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 28 | 0.929 | 0.964 | -0.036 | [-0.107, +0.000] | 0/1/27 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 29 | 0.966 | 0.966 | +0.000 | [-0.103, +0.103] | 1/1/27 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 29 | 0.931 | 0.414 | +0.517 | [+0.345, +0.690] | 15/0/14 | 0.000 | agent-test-20261107-qwen32b-w4 hơn |
| không trả lời sai | tính toán | 25 | 0.880 | 0.880 | +0.000 | [-0.200, +0.200] | 3/3/19 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 111 | 0.928 | 0.802 | +0.126 | [+0.045, +0.207] | 19/5/87 | 0.007 | agent-test-20261107-qwen32b-w4 hơn |
| recall trích dẫn | tra cứu trực tiếp | 28 | 0.929 | 0.964 | -0.036 | [-0.107, +0.000] | 0/1/27 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 29 | 0.603 | 0.586 | +0.017 | [-0.086, +0.121] | 5/4/20 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 29 | 0.810 | 0.345 | +0.466 | [+0.293, +0.655] | 14/0/15 | 0.000 | agent-test-20261107-qwen32b-w4 hơn |
| recall trích dẫn | tính toán | 25 | 0.580 | 0.593 | -0.013 | [-0.147, +0.127] | 4/6/15 | 0.754 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 111 | 0.734 | 0.620 | +0.114 | [+0.041, +0.191] | 23/11/77 | 0.058 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 25 | 0.640 | 0.360 | +0.280 | [+0.040, +0.520] | 9/2/14 | 0.065 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 25 | 0.640 | 0.360 | +0.280 | [+0.040, +0.520] | 9/2/14 | 0.065 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 8 | 1.000 | 0.500 | +0.500 | [+0.125, +0.875] | 4/0/4 | 0.125 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 8 | 1.000 | 0.500 | +0.500 | [+0.125, +0.875] | 4/0/4 | 0.125 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q3-01, q3-02, q3-03, q3-04, q3-05, q3-07, q3-11, q3-13, q3-19, q3-25, q3-26, q3-27, q3-30, q4-18, q4-19, q4-20, q4-22, q5-03, q5-04, q5-06, q5-11, q5-14, q5-20, q5-23, q5-24, q5-26.

Câu A thua ở `đúng tổng hợp`: q1-04, q1-08, q2-24, q2-40, q5-16, q5-27.

Chỉ có ở A (không so): q4-01, q4-03, q4-04, q4-10, q4-11, q4-12, q4-13, q4-14, q4-15, q4-16.

