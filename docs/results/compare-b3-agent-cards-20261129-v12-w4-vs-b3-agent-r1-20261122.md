# So từng câu: `b3-agent-cards-20261129-v12-w4` (A) với `b3-agent-r1-20261122` (B)

Split: `all` · 150 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 25 | 0.920 | 0.920 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 25 | 0.880 | 0.920 | -0.040 | [-0.120, +0.000] | 0/1/24 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 35 | 0.714 | 0.714 | +0.000 | [-0.086, +0.086] | 1/1/33 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 25 | 0.880 | 0.880 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 40 | 0.575 | 0.425 | +0.150 | [+0.000, +0.300] | 9/3/28 | 0.146 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 150 | 0.767 | 0.733 | +0.033 | [-0.013, +0.087] | 10/5/135 | 0.302 | không khác biệt có ý nghĩa |
| đúng căn cứ | tra cứu trực tiếp | 25 | 0.920 | 0.920 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 25 | 0.880 | 0.920 | -0.040 | [-0.120, +0.000] | 0/1/24 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 35 | 0.714 | 0.714 | +0.000 | [-0.086, +0.086] | 1/1/33 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tính toán | 40 | 0.800 | 0.775 | +0.025 | [-0.075, +0.125] | 3/2/35 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 125 | 0.816 | 0.816 | +0.000 | [-0.048, +0.040] | 4/4/117 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 25 | 0.920 | 0.920 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 25 | 0.920 | 0.960 | -0.040 | [-0.120, +0.000] | 0/1/24 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 35 | 0.800 | 0.829 | -0.029 | [-0.086, +0.000] | 0/1/34 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tính toán | 40 | 0.975 | 0.925 | +0.050 | [+0.000, +0.125] | 2/0/38 | 0.500 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 125 | 0.904 | 0.904 | +0.000 | [-0.032, +0.032] | 2/2/121 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 25 | 0.920 | 0.920 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 25 | 0.500 | 0.520 | -0.020 | [-0.060, +0.000] | 0/1/24 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 35 | 0.667 | 0.667 | +0.000 | [-0.086, +0.086] | 1/1/33 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 40 | 0.575 | 0.575 | +0.000 | [-0.100, +0.100] | 5/5/30 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 125 | 0.655 | 0.659 | -0.004 | [-0.044, +0.036] | 6/7/112 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 40 | 0.575 | 0.450 | +0.125 | [-0.025, +0.275] | 8/3/29 | 0.227 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 40 | 0.575 | 0.450 | +0.125 | [-0.025, +0.275] | 8/3/29 | 0.227 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 13 | 0.769 | 0.769 | +0.000 | [+0.000, +0.000] | 0/0/13 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 13 | 0.769 | 0.769 | +0.000 | [+0.000, +0.000] | 0/0/13 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | Tổng | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | ngoài phạm vi / không căn cứ | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | Tổng | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q3-61, q5-36, q5-38, q5-40, q5-44, q5-50, q5-51, q5-55, q5-71, q5-72.

Câu A thua ở `đúng tổng hợp`: q2-51, q3-59, q5-53, q5-57, q5-64.

