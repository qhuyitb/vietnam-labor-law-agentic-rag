# So từng câu: `agent-test-20261107-qwen32b-w4` (A) với `agent-test-20261107` (B)

Split: `test` · 129 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 28 | 0.893 | 0.964 | -0.071 | [-0.179, +0.000] | 0/2/26 | 0.500 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 29 | 0.862 | 0.897 | -0.034 | [-0.103, +0.000] | 0/1/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 29 | 0.862 | 0.828 | +0.034 | [+0.000, +0.103] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 18 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/18 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 25 | 0.600 | 0.320 | +0.280 | [+0.080, +0.480] | 8/1/16 | 0.039 | agent-test-20261107-qwen32b-w4 hơn |
| đúng tổng hợp | Tổng | 129 | 0.837 | 0.798 | +0.039 | [-0.016, +0.093] | 9/4/116 | 0.267 | không khác biệt có ý nghĩa |
| đúng căn cứ | tra cứu trực tiếp | 28 | 0.893 | 0.964 | -0.071 | [-0.179, +0.000] | 0/2/26 | 0.500 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 29 | 0.862 | 0.897 | -0.034 | [-0.103, +0.000] | 0/1/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 29 | 0.862 | 0.828 | +0.034 | [+0.000, +0.103] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tính toán | 25 | 0.840 | 0.680 | +0.160 | [-0.040, +0.360] | 6/2/17 | 0.289 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 111 | 0.865 | 0.847 | +0.018 | [-0.045, +0.081] | 7/5/99 | 0.774 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 28 | 0.929 | 0.964 | -0.036 | [-0.107, +0.000] | 0/1/27 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 29 | 0.966 | 0.931 | +0.034 | [+0.000, +0.103] | 1/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 29 | 0.931 | 0.862 | +0.069 | [+0.000, +0.172] | 2/0/27 | 0.500 | không khác biệt có ý nghĩa |
| không trả lời sai | tính toán | 25 | 0.880 | 0.840 | +0.040 | [-0.080, +0.200] | 2/1/22 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 111 | 0.928 | 0.901 | +0.027 | [-0.018, +0.072] | 5/2/104 | 0.453 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 28 | 0.929 | 0.964 | -0.036 | [-0.107, +0.000] | 0/1/27 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 29 | 0.603 | 0.546 | +0.057 | [-0.040, +0.155] | 6/3/20 | 0.508 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 29 | 0.810 | 0.810 | +0.000 | [-0.052, +0.052] | 1/1/27 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 25 | 0.580 | 0.500 | +0.080 | [-0.080, +0.240] | 7/5/13 | 0.774 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 111 | 0.734 | 0.710 | +0.024 | [-0.026, +0.075] | 14/10/87 | 0.541 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 25 | 0.640 | 0.360 | +0.280 | [+0.080, +0.480] | 8/1/16 | 0.039 | agent-test-20261107-qwen32b-w4 hơn |
| số đúng | Tổng | 25 | 0.640 | 0.360 | +0.280 | [+0.080, +0.480] | 8/1/16 | 0.039 | agent-test-20261107-qwen32b-w4 hơn |
| không bịa | ngoài phạm vi / không căn cứ | 8 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/8 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 8 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/8 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | ngoài phạm vi / không căn cứ | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | Tổng | 10 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q3-31, q5-03, q5-04, q5-11, q5-13, q5-15, q5-20, q5-23, q5-29.

Câu A thua ở `đúng tổng hợp`: q1-04, q1-08, q2-40, q5-27.

