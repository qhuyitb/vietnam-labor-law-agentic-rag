# So từng câu: `agent-dev-20261107-fix1` (A) với `dev-20261107-verify` (B)

Split: `dev` · 47 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 16 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/16 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 6 | 1.000 | 0.333 | +0.667 | [+0.333, +1.000] | 4/0/2 | 0.125 | không khác biệt có ý nghĩa |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 5 | 0.800 | 0.200 | +0.600 | [+0.200, +1.000] | 3/0/2 | 0.250 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 8 | 0.375 | 0.250 | +0.125 | [-0.250, +0.500] | 2/1/5 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 47 | 0.872 | 0.702 | +0.170 | [+0.043, +0.298] | 9/1/37 | 0.021 | agent-dev-20261107-fix1 hơn |
| đúng căn cứ | tra cứu trực tiếp | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 16 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/16 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 6 | 1.000 | 0.333 | +0.667 | [+0.333, +1.000] | 4/0/2 | 0.125 | không khác biệt có ý nghĩa |
| đúng căn cứ | tính toán | 8 | 0.875 | 1.000 | -0.125 | [-0.375, +0.000] | 0/1/7 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 42 | 0.976 | 0.905 | +0.071 | [-0.024, +0.167] | 4/1/37 | 0.375 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 16 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/16 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 6 | 1.000 | 0.333 | +0.667 | [+0.333, +1.000] | 4/0/2 | 0.125 | không khác biệt có ý nghĩa |
| không trả lời sai | tính toán | 8 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/8 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 42 | 1.000 | 0.905 | +0.095 | [+0.024, +0.190] | 4/0/38 | 0.125 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 16 | 0.479 | 0.510 | -0.031 | [-0.094, +0.000] | 0/1/15 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 6 | 0.917 | 0.250 | +0.667 | [+0.333, +0.917] | 5/0/1 | 0.062 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 8 | 0.500 | 0.750 | -0.250 | [-0.438, -0.062] | 0/4/4 | 0.125 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 42 | 0.694 | 0.659 | +0.036 | [-0.060, +0.143] | 5/5/32 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 8 | 0.375 | 0.250 | +0.125 | [-0.250, +0.500] | 2/1/5 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 8 | 0.375 | 0.250 | +0.125 | [-0.250, +0.500] | 2/1/5 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 5 | 0.800 | 0.200 | +0.600 | [+0.200, +1.000] | 3/0/2 | 0.250 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 5 | 0.800 | 0.200 | +0.600 | [+0.200, +1.000] | 3/0/2 | 0.250 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q3-06, q3-12, q3-18, q3-21, q4-08, q4-17, q4-21, q5-01, q5-10.

Câu A thua ở `đúng tổng hợp`: q5-08.

Chỉ có ở A (không so): q4-02, q4-09.

