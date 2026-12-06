# So từng câu: `b3-agent-r1-20261122` (A) với `b3-baseline-r1-20261122` (B)

Split: `all` · 150 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 25 | 0.920 | 0.920 | +0.000 | [-0.120, +0.120] | 1/1/23 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 25 | 0.920 | 0.920 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 35 | 0.714 | 0.400 | +0.314 | [+0.114, +0.514] | 14/3/18 | 0.013 | b3-agent-r1-20261122 hơn |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 25 | 0.880 | 0.040 | +0.840 | [+0.680, +0.960] | 21/0/4 | 0.000 | b3-agent-r1-20261122 hơn |
| đúng tổng hợp | tính toán | 40 | 0.425 | 0.325 | +0.100 | [-0.100, +0.300] | 11/7/22 | 0.481 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 150 | 0.733 | 0.493 | +0.240 | [+0.147, +0.333] | 47/11/92 | 0.000 | b3-agent-r1-20261122 hơn |
| đúng căn cứ | tra cứu trực tiếp | 25 | 0.920 | 0.920 | +0.000 | [-0.120, +0.120] | 1/1/23 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 25 | 0.920 | 0.920 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 35 | 0.714 | 0.400 | +0.314 | [+0.114, +0.514] | 14/3/18 | 0.013 | b3-agent-r1-20261122 hơn |
| đúng căn cứ | tính toán | 40 | 0.775 | 0.925 | -0.150 | [-0.275, -0.050] | 0/6/34 | 0.031 | b3-baseline-r1-20261122 hơn |
| đúng căn cứ | Tổng | 125 | 0.816 | 0.776 | +0.040 | [-0.040, +0.120] | 15/10/100 | 0.424 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 25 | 0.920 | 0.920 | +0.000 | [-0.120, +0.120] | 1/1/23 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 25 | 0.960 | 0.920 | +0.040 | [+0.000, +0.120] | 1/0/24 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 35 | 0.829 | 0.457 | +0.371 | [+0.171, +0.571] | 15/2/18 | 0.002 | b3-agent-r1-20261122 hơn |
| không trả lời sai | tính toán | 40 | 0.925 | 0.925 | +0.000 | [-0.075, +0.075] | 1/1/38 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 125 | 0.904 | 0.792 | +0.112 | [+0.040, +0.184] | 18/4/103 | 0.004 | b3-agent-r1-20261122 hơn |
| recall trích dẫn | tra cứu trực tiếp | 25 | 0.920 | 0.920 | +0.000 | [-0.120, +0.120] | 1/1/23 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 25 | 0.520 | 0.553 | -0.033 | [-0.087, +0.000] | 0/2/23 | 0.500 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 35 | 0.667 | 0.324 | +0.343 | [+0.143, +0.543] | 15/3/17 | 0.008 | b3-agent-r1-20261122 hơn |
| recall trích dẫn | tính toán | 40 | 0.575 | 0.738 | -0.163 | [-0.275, -0.062] | 2/12/26 | 0.013 | b3-baseline-r1-20261122 hơn |
| recall trích dẫn | Tổng | 125 | 0.659 | 0.621 | +0.037 | [-0.039, +0.116] | 18/18/89 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 40 | 0.450 | 0.325 | +0.125 | [-0.100, +0.325] | 12/7/21 | 0.359 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 40 | 0.450 | 0.325 | +0.125 | [-0.100, +0.325] | 12/7/21 | 0.359 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 13 | 0.769 | 0.077 | +0.692 | [+0.462, +0.923] | 9/0/4 | 0.004 | b3-agent-r1-20261122 hơn |
| không bịa | Tổng | 13 | 0.769 | 0.077 | +0.692 | [+0.462, +0.923] | 9/0/4 | 0.004 | b3-agent-r1-20261122 hơn |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 12 | 1.000 | 0.417 | +0.583 | [+0.333, +0.833] | 7/0/5 | 0.016 | b3-agent-r1-20261122 hơn |
| không trả lời câu ngoài phạm vi | Tổng | 12 | 1.000 | 0.417 | +0.583 | [+0.333, +0.833] | 7/0/5 | 0.016 | b3-agent-r1-20261122 hơn |
| từ chối đúng | ngoài phạm vi / không căn cứ | 12 | 1.000 | 0.000 | +1.000 | [+1.000, +1.000] | 12/0/0 | 0.000 | b3-agent-r1-20261122 hơn |
| từ chối đúng | Tổng | 12 | 1.000 | 0.000 | +1.000 | [+1.000, +1.000] | 12/0/0 | 0.000 | b3-agent-r1-20261122 hơn |

Câu A thắng ở `đúng tổng hợp`: q1-63, q3-36, q3-37, q3-38, q3-39, q3-42, q3-43, q3-46, q3-48, q3-52, q3-54, q3-55, q3-56, q3-59, q3-62, q4-26, q4-27, q4-28, q4-29, q4-30, q4-31, q4-32, q4-33, q4-34, q4-35, q4-36, q4-37, q4-39, q4-40, q4-41, q4-42, q4-43, q4-46, q4-47, q4-48, q4-50, q5-35, q5-39, q5-43, q5-45, q5-47, q5-48, q5-53, q5-57, q5-62, q5-64, q5-67.

Câu A thua ở `đúng tổng hợp`: q1-59, q3-61, q3-67, q3-68, q5-36, q5-55, q5-59, q5-66, q5-69, q5-70, q5-72.

