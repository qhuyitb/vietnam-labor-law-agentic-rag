# So từng câu: `agent-test-20261107-r2-w4` (A) với `agent-test-20261107` (B)

Split: `test` · 129 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 29 | 0.828 | 0.897 | -0.069 | [-0.172, +0.000] | 0/2/27 | 0.500 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 29 | 0.828 | 0.828 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 18 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/18 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 25 | 0.360 | 0.320 | +0.040 | [+0.000, +0.120] | 1/0/24 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 129 | 0.791 | 0.798 | -0.008 | [-0.039, +0.016] | 1/2/126 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 29 | 0.828 | 0.897 | -0.069 | [-0.172, +0.000] | 0/2/27 | 0.500 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 29 | 0.828 | 0.828 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tính toán | 25 | 0.800 | 0.680 | +0.120 | [+0.000, +0.240] | 3/0/22 | 0.250 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 111 | 0.856 | 0.847 | +0.009 | [-0.027, +0.054] | 3/2/106 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 29 | 0.862 | 0.931 | -0.069 | [-0.172, +0.000] | 0/2/27 | 0.500 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 29 | 0.862 | 0.862 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tính toán | 25 | 0.880 | 0.840 | +0.040 | [+0.000, +0.120] | 1/0/24 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 111 | 0.892 | 0.901 | -0.009 | [-0.045, +0.018] | 1/2/108 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 29 | 0.500 | 0.546 | -0.046 | [-0.115, +0.000] | 0/2/27 | 0.500 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 29 | 0.810 | 0.810 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 25 | 0.553 | 0.500 | +0.053 | [+0.000, +0.120] | 3/0/22 | 0.250 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 111 | 0.710 | 0.710 | +0.000 | [-0.024, +0.021] | 3/2/106 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 25 | 0.400 | 0.360 | +0.040 | [+0.000, +0.120] | 1/0/24 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 25 | 0.400 | 0.360 | +0.040 | [+0.000, +0.120] | 1/0/24 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 8 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/8 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 8 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/8 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q5-20.

Câu A thua ở `đúng tổng hợp`: q2-29, q2-45.

