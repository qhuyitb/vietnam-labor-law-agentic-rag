# So từng câu: `agent-test-20261107-r2-w4` (A) với `test-20261107-verify-r2-w4` (B)

Split: `test` · 129 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 29 | 0.828 | 0.931 | -0.103 | [-0.241, +0.000] | 0/3/26 | 0.250 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 29 | 0.828 | 0.414 | +0.414 | [+0.207, +0.621] | 13/1/15 | 0.002 | agent-test-20261107-r2-w4 hơn |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 18 | 1.000 | 0.278 | +0.722 | [+0.500, +0.944] | 13/0/5 | 0.000 | agent-test-20261107-r2-w4 hơn |
| đúng tổng hợp | tính toán | 25 | 0.360 | 0.320 | +0.040 | [-0.200, +0.280] | 5/4/16 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 129 | 0.791 | 0.612 | +0.178 | [+0.093, +0.271] | 31/8/90 | 0.000 | agent-test-20261107-r2-w4 hơn |
| đúng căn cứ | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 29 | 0.828 | 0.931 | -0.103 | [-0.241, +0.000] | 0/3/26 | 0.250 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 29 | 0.828 | 0.414 | +0.414 | [+0.207, +0.621] | 13/1/15 | 0.002 | agent-test-20261107-r2-w4 hơn |
| đúng căn cứ | tính toán | 25 | 0.800 | 0.880 | -0.080 | [-0.320, +0.120] | 3/5/17 | 0.727 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 111 | 0.856 | 0.793 | +0.063 | [-0.027, +0.153] | 16/9/86 | 0.230 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 29 | 0.862 | 0.966 | -0.103 | [-0.207, +0.000] | 0/3/26 | 0.250 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 29 | 0.862 | 0.414 | +0.448 | [+0.276, +0.621] | 13/0/16 | 0.000 | agent-test-20261107-r2-w4 hơn |
| không trả lời sai | tính toán | 25 | 0.880 | 0.880 | +0.000 | [-0.200, +0.200] | 3/3/19 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 111 | 0.892 | 0.802 | +0.090 | [+0.009, +0.171] | 16/6/89 | 0.052 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 29 | 0.500 | 0.586 | -0.086 | [-0.172, +0.000] | 1/6/22 | 0.125 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 29 | 0.810 | 0.345 | +0.466 | [+0.276, +0.655] | 15/1/13 | 0.001 | agent-test-20261107-r2-w4 hơn |
| recall trích dẫn | tính toán | 25 | 0.553 | 0.593 | -0.040 | [-0.220, +0.140] | 6/7/12 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 111 | 0.710 | 0.620 | +0.090 | [+0.012, +0.171] | 22/14/75 | 0.243 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 25 | 0.400 | 0.360 | +0.040 | [-0.200, +0.280] | 5/4/16 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 25 | 0.400 | 0.360 | +0.040 | [-0.200, +0.280] | 5/4/16 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 8 | 1.000 | 0.625 | +0.375 | [+0.125, +0.750] | 3/0/5 | 0.250 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 8 | 1.000 | 0.625 | +0.375 | [+0.125, +0.750] | 3/0/5 | 0.250 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 10 | 1.000 | 0.400 | +0.600 | [+0.300, +0.900] | 6/0/4 | 0.031 | agent-test-20261107-r2-w4 hơn |
| không trả lời câu ngoài phạm vi | Tổng | 10 | 1.000 | 0.400 | +0.600 | [+0.300, +0.900] | 6/0/4 | 0.031 | agent-test-20261107-r2-w4 hơn |
| từ chối đúng | ngoài phạm vi / không căn cứ | 10 | 1.000 | 0.000 | +1.000 | [+1.000, +1.000] | 10/0/0 | 0.002 | agent-test-20261107-r2-w4 hơn |
| từ chối đúng | Tổng | 10 | 1.000 | 0.000 | +1.000 | [+1.000, +1.000] | 10/0/0 | 0.002 | agent-test-20261107-r2-w4 hơn |

Câu A thắng ở `đúng tổng hợp`: q3-01, q3-02, q3-03, q3-04, q3-05, q3-07, q3-11, q3-13, q3-19, q3-25, q3-26, q3-27, q3-30, q4-01, q4-03, q4-04, q4-10, q4-11, q4-12, q4-13, q4-14, q4-15, q4-16, q4-18, q4-20, q4-22, q5-06, q5-14, q5-20, q5-24, q5-26.

Câu A thua ở `đúng tổng hợp`: q2-24, q2-29, q2-45, q3-31, q5-13, q5-15, q5-16, q5-29.

