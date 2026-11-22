# So từng câu: `agent-dev-20261118-calc-table-full-w4` (A) với `agent-dev-20261107-fix1` (B)

Split: `dev` · 49 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 16 | 0.938 | 1.000 | -0.062 | [-0.188, +0.000] | 0/1/15 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 6 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/6 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 7 | 0.714 | 0.857 | -0.143 | [-0.429, +0.000] | 0/1/6 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 8 | 0.625 | 0.375 | +0.250 | [-0.375, +0.750] | 4/2/2 | 0.688 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 49 | 0.878 | 0.878 | +0.000 | [-0.102, +0.102] | 4/4/41 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tra cứu trực tiếp | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 16 | 0.938 | 1.000 | -0.062 | [-0.188, +0.000] | 0/1/15 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 6 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/6 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tính toán | 8 | 0.875 | 0.875 | +0.000 | [-0.375, +0.375] | 1/1/6 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 42 | 0.952 | 0.976 | -0.024 | [-0.119, +0.048] | 1/2/39 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 16 | 0.938 | 1.000 | -0.062 | [-0.188, +0.000] | 0/1/15 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 6 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/6 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tính toán | 8 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/8 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 42 | 0.976 | 1.000 | -0.024 | [-0.071, +0.000] | 0/1/41 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 12 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/12 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 16 | 0.479 | 0.479 | +0.000 | [-0.094, +0.094] | 1/1/14 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 6 | 0.917 | 0.917 | +0.000 | [+0.000, +0.000] | 0/0/6 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 8 | 0.625 | 0.500 | +0.125 | [+0.000, +0.312] | 2/0/6 | 0.500 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 42 | 0.718 | 0.694 | +0.024 | [-0.024, +0.071] | 3/1/38 | 0.625 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 8 | 0.625 | 0.375 | +0.250 | [-0.375, +0.750] | 4/2/2 | 0.688 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 8 | 0.625 | 0.375 | +0.250 | [-0.375, +0.750] | 4/2/2 | 0.688 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 5 | 0.600 | 0.800 | -0.200 | [-0.600, +0.000] | 0/1/4 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 5 | 0.600 | 0.800 | -0.200 | [-0.600, +0.000] | 0/1/4 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 2 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/2 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | Tổng | 2 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/2 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | ngoài phạm vi / không căn cứ | 2 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/2 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | Tổng | 2 | 1.000 | 1.000 | +0.000 | [+0.000, +0.000] | 0/0/2 | 1.000 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q5-02, q5-08, q5-28, q5-30.

Câu A thua ở `đúng tổng hợp`: q2-21, q4-08, q5-01, q5-10.

