# So từng câu: `test-20261107-verify-r2-w4` (A) với `test-20261107-verify-full` (B)

Split: `test` · 129 câu có ở cả hai run và chạy không lỗi.

`thắng/thua/hòa` đếm số câu A điểm cao hơn / thấp hơn / bằng B. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu (recall trích dẫn), hai phía, trên số câu thắng và thua. `KTC 95%` là khoảng bootstrap (10.000 lần, lấy lại theo cặp câu) của A − B. Chỉ kết luận hơn khi p < 0,05.

| Độ đo | Nhóm | n | A | B | A − B | KTC 95% | thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | nhiều bước | 29 | 0.931 | 0.931 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | hiệu lực | 29 | 0.414 | 0.414 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | ngoài phạm vi / không căn cứ | 18 | 0.278 | 0.222 | +0.056 | [+0.000, +0.167] | 1/0/17 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | tính toán | 25 | 0.320 | 0.320 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| đúng tổng hợp | Tổng | 129 | 0.612 | 0.605 | +0.008 | [+0.000, +0.023] | 1/0/128 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | nhiều bước | 29 | 0.931 | 0.931 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | hiệu lực | 29 | 0.414 | 0.414 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | tính toán | 25 | 0.880 | 0.880 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| đúng căn cứ | Tổng | 111 | 0.793 | 0.793 | +0.000 | [+0.000, +0.000] | 0/0/111 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | nhiều bước | 29 | 0.966 | 0.966 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | hiệu lực | 29 | 0.414 | 0.414 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | tính toán | 25 | 0.880 | 0.880 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời sai | Tổng | 111 | 0.802 | 0.802 | +0.000 | [+0.000, +0.000] | 0/0/111 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tra cứu trực tiếp | 28 | 0.964 | 0.964 | +0.000 | [+0.000, +0.000] | 0/0/28 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | nhiều bước | 29 | 0.586 | 0.586 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | hiệu lực | 29 | 0.345 | 0.345 | +0.000 | [+0.000, +0.000] | 0/0/29 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | tính toán | 25 | 0.593 | 0.593 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| recall trích dẫn | Tổng | 111 | 0.620 | 0.620 | +0.000 | [+0.000, +0.000] | 0/0/111 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | tính toán | 25 | 0.360 | 0.360 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| số đúng | Tổng | 25 | 0.360 | 0.360 | +0.000 | [+0.000, +0.000] | 0/0/25 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | ngoài phạm vi / không căn cứ | 8 | 0.625 | 0.500 | +0.125 | [+0.000, +0.375] | 1/0/7 | 1.000 | không khác biệt có ý nghĩa |
| không bịa | Tổng | 8 | 0.625 | 0.500 | +0.125 | [+0.000, +0.375] | 1/0/7 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | ngoài phạm vi / không căn cứ | 10 | 0.400 | 0.400 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| không trả lời câu ngoài phạm vi | Tổng | 10 | 0.400 | 0.400 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | ngoài phạm vi / không căn cứ | 10 | 0.000 | 0.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |
| từ chối đúng | Tổng | 10 | 0.000 | 0.000 | +0.000 | [+0.000, +0.000] | 0/0/10 | 1.000 | không khác biệt có ý nghĩa |

Câu A thắng ở `đúng tổng hợp`: q4-19.

Câu A thua ở `đúng tổng hợp`: không.

