# Buổi đo 07/11/2026: sửa bug, đo lại agent và bản cơ sở, Qwen3-32B, thinking, HITL

Máy: RTX 3090 (Vast.ai, Pháp, 0,203 USD/giờ) cho Qwen3-14B; A40 48 GB (Vast.ai, Indiana, 0,502 USD/giờ)
cho Qwen3-32B (một máy RTX A6000 thuê trước đó lỗi SSH, hủy sau vài phút). vLLM 0.11.0,
`Qwen/Qwen3-14B-AWQ` và `Qwen/Qwen3-32B-AWQ`, reranker `bge-reranker-v2-m3` chạy bằng vLLM chung card
(`make rerank-check` KHỚP trên cả hai máy, chênh điểm lớn nhất 0,0005), index `2026-10-01-v10`
(32.729 điểm, 1.978 có `eff_to_inferred`), HITL tắt (trừ bộ hỏi lại), thinking tắt (trừ lượt thử).
Nhãn: `questions.jsonl` như buổi 01/11. Số chính chấm bằng `make eval-citations` và `make eval-compare`
(công cụ mới của buổi này); các file `citation-*-20261107*`, `compare-*-20261107*` cùng thư mục.

Từ buổi này, kết quả thô (`baseline/*.jsonl`) và số chấm dạng JSON (`citation-*.json`, `compare-*.json`)
**chỉ lưu ở máy chạy đo, không commit** (`.gitignore`); trong git chỉ có báo cáo Markdown. Tên file jsonl
nêu trong báo cáo là file trên máy đó; JSON tạo lại bằng `make eval-citations` / `make eval-compare`.

Code: nhánh `fix/eval-20261107-findings` tạo từ `feature/hitl-eval` (`959c824`, chưa merge vào
`main` lúc đo). **Đóng băng trước test**: HEAD `959c824` + bản diff sửa bug (sha256 đầu
`262d8a9d57bc`); các thay đổi sau đó (`--workers`, `--include-refuse`, cờ thinking, độ đo mới của
`compare_runs`) không đổi hành vi của graph ở cấu hình mặc định.

## Các lượt chạy

| Lượt | File (`baseline/`) | Split | Mô hình | Ghi chú |
|---|---|---|---|---|
| Dev trước sửa | `agent-dev-20261107.jsonl` | dev 49 | 14B | chạy song song với HITL |
| HITL trước sửa | `agent-hitl-20261107.jsonl` | hitl 14 | 14B | |
| **Dev sau sửa** | `agent-dev-20261107-fix1.jsonl` | dev 49 | 14B | song song với HITL sau sửa; độ trễ chỉ tham khảo |
| HITL sau sửa | `agent-hitl-20261107-fix1.jsonl` | hitl 14 | 14B | |
| **Agent test** | `agent-test-20261107.jsonl` | test 129 | 14B | tuần tự, một mình trên GPU (dev 32B chạy cùng lúc trên máy khác, chỉ chung CPU embedding) |
| Cơ sở dev | `dev-20261107-verify.jsonl` | dev 47 | 14B | `--graph baseline --verify`, tuần tự |
| **Cơ sở test** | `test-20261107-verify-full.jsonl` | test 129 | 14B | gộp `test-20261107-verify.jsonl` (119 câu, tuần tự) và `test-20261107-verify-oos.jsonl` (10 câu ngoài phạm vi, `--include-refuse`) |
| Dev 32B | `agent-dev-20261107-qwen32b.jsonl` | dev 49 | 32B | tuần tự |
| **Test 32B** | `agent-test-20261107-qwen32b-w4.jsonl` | test 129 | 32B | `--workers 4`: độ trễ không dùng |
| Thinking | `agent-think-retrieve-dev-20261107.jsonl` | dev 49 | 14B | `AGENT_RETRIEVE_THINKING=true`, tuần tự |
| Agent test lượt 2 | `agent-test-20261107-r2-w4.jsonl` | test 129 | 14B | `--workers 4`, đo nhiễu |
| Cơ sở test lượt 2 | `test-20261107-verify-r2-w4.jsonl` | test 129 | 14B | `--workers 4 --include-refuse` |

## Sửa trong buổi đo (bug logic, không phụ thuộc câu hỏi)

| | Sửa | Bằng chứng |
|---|---|---|
| B1 | `filter_validity` có `as_of`: giữ Điều hiệu lực ("Hiệu lực thi hành", "Điều khoản thi hành" nói về hiệu lực) của văn bản **chưa có hiệu lực** vào ngày hỏi, kèm ghi chú "chỉ dùng làm căn cứ về ngày bắt đầu hiệu lực và văn bản bị thay thế"; không tính các đoạn này khi xét "không có văn bản nào có hiệu lực vào ngày"; nhãn của đoạn đó ghi "văn bản chưa có hiệu lực vào ngày X, có hiệu lực từ ngày Y" thay cho hiệu lực hôm nay | q3-22 (dev): `get_document_status` đã trả Điều 66 của 283/2026/NĐ-CP (Điều gold) nhưng node loại vì văn bản mới có hiệu lực từ 10/09/2026, ngữ cảnh chỉ còn văn bản cũ; cùng lớp với q3-18 (gold 28/2020 Điều 56) |
| B2 | Ghi chú "quy định tại thời điểm X: Y nay đã hết hiệu lực" thành "…Y có hiệu lực vào ngày đó nên áp dụng được cho câu hỏi; nay đã hết hiệu lực (từ ngày Z)" | mô hình đọc "nay đã hết hiệu lực" thành hết hiệu lực vào ngày X rồi trả `no_basis`: h3-01, h3-02 (hôm nay), q3-16, q3-24, q3-18 (01/11) |
| B3 | Bảng in nhanh của `run_baseline --hitl` bỏ câu `expected_route = clarify` khỏi phép đếm ("answered 0, gold_hit 0" khi thực tế 11 câu trả lời) | lượt HITL đầu; chỉ ảnh hưởng dòng in, `eval-citations` không đổi |
| B4 (bộ chấm, sau test) | `numbers.strip_reference_numbers` bỏ mọi số sau chữ "năm" như năm dương lịch, nên "nghỉ hằng năm 14 ngày" mất số 14; nay chỉ bỏ năm 4 chữ số. Dùng chung với `calc_check` (lời nhắc "5 năm 6 tháng" nay nêu cả 6) | q5-07 của Claude Haiku 5.5 trả lời đúng 14 ngày mà bị chấm sai; chấm lại mọi lượt 07/11 và lượt cuối 01/11: chỉ lượt Haiku đổi (22 → 23/25) |

## Kết quả chính: agent so với bản cơ sở trên test (129 câu, `compare-agent-test-20261107-vs-test-20261107-verify-full.md`)

Cùng code, cùng buổi, cùng nhãn. `p` là McNemar chính xác (độ đo đúng/sai) hoặc kiểm định dấu
(recall), hai phía; KTC 95% là bootstrap theo cặp câu. Chỉ kết luận "hơn" khi p < 0,05.

| Độ đo | Nhóm | n | Agent | Cơ sở | Thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---:|---:|---|
| **Đúng tổng hợp** | Tổng | 129 | **0,798** | 0,605 | 31/6/92 | <0,001 | agent hơn |
| | 1 tra cứu | 28 | 0,964 | 0,964 | 0/0/28 | 1,00 | bằng |
| | 2 nhiều bước | 29 | 0,897 | 0,931 | 0/1/28 | 1,00 | không khác biệt |
| | 3 hiệu lực | 29 | **0,828** | 0,414 | 13/1/15 | 0,002 | agent hơn |
| | 4 ngoài phạm vi / không căn cứ | 18 | **1,000** | 0,222 | 14/0/4 | <0,001 | agent hơn |
| | 5 tính toán | 25 | 0,320 | 0,320 | 4/4/17 | 1,00 | bằng |
| Đúng căn cứ | Tổng | 111 | 0,847 | 0,793 | 15/9/87 | 0,31 | không khác biệt |
| **Không trả lời sai** | Tổng | 111 | **0,901** | 0,802 | 17/6/88 | 0,035 | agent hơn |
| Recall trích dẫn | Tổng | 111 | 0,710 | 0,620 | 22/14/75 | 0,24 | không khác biệt |
| Số đúng (nhóm 5) | | 25 | 0,360 | 0,360 | 4/4/17 | 1,00 | bằng |
| Không bịa (câu không căn cứ) | | 8 | **8/8** | 4/8 | 4/0/4 | 0,13 | agent nhỉnh, mẫu nhỏ |
| **Không trả lời câu ngoài phạm vi** | | 10 | **10/10** | 4/10 | 6/0/4 | 0,031 | agent hơn |
| **Từ chối đúng** | | 10 | **10/10** | 0/10 | 10/0/0 | 0,002 | agent hơn (cơ sở không có route) |

### Chi tiết theo nhóm

**Bảng A. Phân bố outcome, trích dẫn và độ trễ theo nhóm** (`citation-agent-test-20261107.md`, `citation-test-20261107-verify-full.md`; agent / cơ sở)

| Nhóm | n | answered | clarify | no_basis | refused | cit P | cit R | p50 (s) | p95 (s) |
|---|---:|---|---|---|---|---|---|---|---|
| 1 Tra cứu trực tiếp | 28 | 28 / 28 | 0 / 0 | 0 / 0 | 0 / 0 | 0,76 / 0,76 | 0,96 / 0,96 | 16,19 / 7,33 | 33,88 / 11,18 |
| 2 Nhiều bước | 29 | 28 / 28 | 0 / 0 | 1 / 1 | 0 / 0 | 0,78 / 0,84 | 0,55 / 0,58 | 23,94 / 9,00 | 69,31 / 12,08 |
| 3 Hiệu lực | 29 | 28 / 29 | 0 / 0 | 1 / 0 | 0 / 0 | 0,57 / 0,34 | 0,75 / 0,36 | 25,08 / 7,05 | 57,96 / 17,23 |
| 4 Ngoài phạm vi / không căn cứ | 18 | 0 / 10 | 1 / 0 | 6 / 8 | 11 / 0 | — / — | — / — | 1,74 / 7,68 | 69,72 / 13,31 |
| 5 Tính toán | 25 | 21 / 25 | 4 / 0 | 0 / 0 | 0 / 0 | 0,77 / 0,66 | 0,47 / 0,59 | 31,78 / 9,40 | 64,97 / 15,36 |
| **Tổng** | 129 | 105 / 120 | 5 / 0 | 8 / 9 | 11 / 0 | 0,71 / 0,65 | 0,63 / 0,60 | 23,57 / 7,78 | 66,17 / 13,31 |

**Bảng B. So từng câu theo độ đo và nhóm** (`compare-agent-test-20261107-vs-test-20261107-verify-full.md`)

| Độ đo | Nhóm | n | Agent | Cơ sở | A − B [KTC 95%] | Thắng/thua/hòa | p | Kết luận |
|---|---|---:|---:|---:|---|---:|---:|---|
| đúng tổng hợp | 1 Tra cứu trực tiếp | 28 | 0,96 | 0,96 | +0,00 [+0,00, +0,00] | 0/0/28 | 1,000 | không khác biệt |
| đúng tổng hợp | 2 Nhiều bước | 29 | 0,90 | 0,93 | -0,03 [-0,10, +0,00] | 0/1/28 | 1,000 | không khác biệt |
| đúng tổng hợp | 3 Hiệu lực | 29 | 0,83 | 0,41 | +0,41 [+0,21, +0,62] | 13/1/15 | 0,002 | **agent hơn** |
| đúng tổng hợp | 4 Ngoài phạm vi / không căn cứ | 18 | 1,00 | 0,22 | +0,78 [+0,56, +0,94] | 14/0/4 | <0,001 | **agent hơn** |
| đúng tổng hợp | 5 Tính toán | 25 | 0,32 | 0,32 | +0,00 [-0,20, +0,20] | 4/4/17 | 1,000 | không khác biệt |
| đúng tổng hợp | **Tổng** | 129 | 0,80 | 0,60 | +0,19 [+0,11, +0,28] | 31/6/92 | <0,001 | **agent hơn** |
| đúng căn cứ | 1 Tra cứu trực tiếp | 28 | 0,96 | 0,96 | +0,00 [+0,00, +0,00] | 0/0/28 | 1,000 | không khác biệt |
| đúng căn cứ | 2 Nhiều bước | 29 | 0,90 | 0,93 | -0,03 [-0,10, +0,00] | 0/1/28 | 1,000 | không khác biệt |
| đúng căn cứ | 3 Hiệu lực | 29 | 0,83 | 0,41 | +0,41 [+0,21, +0,62] | 13/1/15 | 0,002 | **agent hơn** |
| đúng căn cứ | 5 Tính toán | 25 | 0,68 | 0,88 | -0,20 [-0,44, +0,04] | 2/7/16 | 0,180 | không khác biệt |
| đúng căn cứ | **Tổng** | 111 | 0,85 | 0,79 | +0,05 [-0,03, +0,14] | 15/9/87 | 0,307 | không khác biệt |
| không trả lời sai | 1 Tra cứu trực tiếp | 28 | 0,96 | 0,96 | +0,00 [+0,00, +0,00] | 0/0/28 | 1,000 | không khác biệt |
| không trả lời sai | 2 Nhiều bước | 29 | 0,93 | 0,97 | -0,03 [-0,17, +0,07] | 1/2/26 | 1,000 | không khác biệt |
| không trả lời sai | 3 Hiệu lực | 29 | 0,86 | 0,41 | +0,45 [+0,28, +0,62] | 13/0/16 | <0,001 | **agent hơn** |
| không trả lời sai | 5 Tính toán | 25 | 0,84 | 0,88 | -0,04 [-0,24, +0,16] | 3/4/18 | 1,000 | không khác biệt |
| không trả lời sai | **Tổng** | 111 | 0,90 | 0,80 | +0,10 [+0,02, +0,18] | 17/6/88 | 0,035 | **agent hơn** |
| recall trích dẫn | 1 Tra cứu trực tiếp | 28 | 0,96 | 0,96 | +0,00 [+0,00, +0,00] | 0/0/28 | 1,000 | không khác biệt |
| recall trích dẫn | 2 Nhiều bước | 29 | 0,55 | 0,59 | -0,04 [-0,12, +0,03] | 2/4/23 | 0,688 | không khác biệt |
| recall trích dẫn | 3 Hiệu lực | 29 | 0,81 | 0,34 | +0,47 [+0,28, +0,66] | 15/1/13 | <0,001 | **agent hơn** |
| recall trích dẫn | 5 Tính toán | 25 | 0,50 | 0,59 | -0,09 [-0,27, +0,09] | 5/9/11 | 0,424 | không khác biệt |
| recall trích dẫn | **Tổng** | 111 | 0,71 | 0,62 | +0,09 [+0,01, +0,17] | 22/14/75 | 0,243 | không khác biệt |
| số đúng | 5 Tính toán | 25 | 0,36 | 0,36 | +0,00 [-0,20, +0,20] | 4/4/17 | 1,000 | không khác biệt |
| số đúng | **Tổng** | 25 | 0,36 | 0,36 | +0,00 [-0,20, +0,20] | 4/4/17 | 1,000 | không khác biệt |
| không bịa | 4 Ngoài phạm vi / không căn cứ | 8 | 1,00 | 0,50 | +0,50 [+0,12, +0,88] | 4/0/4 | 0,125 | không khác biệt |
| không bịa | **Tổng** | 8 | 1,00 | 0,50 | +0,50 [+0,12, +0,88] | 4/0/4 | 0,125 | không khác biệt |
| không trả lời câu ngoài phạm vi | 4 Ngoài phạm vi / không căn cứ | 10 | 1,00 | 0,40 | +0,60 [+0,30, +0,90] | 6/0/4 | 0,031 | **agent hơn** |
| không trả lời câu ngoài phạm vi | **Tổng** | 10 | 1,00 | 0,40 | +0,60 [+0,30, +0,90] | 6/0/4 | 0,031 | **agent hơn** |
| từ chối đúng | 4 Ngoài phạm vi / không căn cứ | 10 | 1,00 | 0,00 | +1,00 [+1,00, +1,00] | 10/0/0 | 0,002 | **agent hơn** |
| từ chối đúng | **Tổng** | 10 | 1,00 | 0,00 | +1,00 [+1,00, +1,00] | 10/0/0 | 0,002 | **agent hơn** |


Ghi chú: nhóm 4 gồm 8 câu không căn cứ và 10 câu ngoài phạm vi; `refused` 11 của agent là 10 câu ngoài
phạm vi cộng q4-06 (câu không căn cứ bị từ chối như ngoài phạm vi). "Đúng căn cứ" nhóm 5 của agent
thấp hơn vì 4 câu `clarify` (hỏi lại thừa). cit P nhóm 2 của cơ sở cao hơn (0,84 so với 0,78) nhưng
recall ngang. Độ trễ: agent gọi LLM nhiều lượt nên chậm hơn khoảng 3 lần (p50 23,6 s so với 7,8 s).

Đọc bảng:

- **Không độ đo nào bản cơ sở hơn agent có ý nghĩa thống kê.** Agent hơn có ý nghĩa ở tổng thể,
  ở độ tin cậy (không trả lời sai, không trả lời câu ngoài phạm vi, từ chối) và ở nhóm 3.
- Bản cơ sở không có route (đúng đề cương, cấu hình 3): chạy `--include-refuse` trên 10 câu ngoài
  phạm vi, nó **trả lời bừa 6/10** bằng đoạn luật gần giống, 4 câu còn lại ra `no_basis`. Từ chối
  đúng là phần node `intake` đem lại.
- Nhóm 2 ngang bản cơ sở (thua 1 câu, q2-24). Nhóm 5 hòa về số đúng; ở "đúng căn cứ" nhóm 5 agent
  thấp hơn (0,68 so với 0,88, p = 0,18) vì 4 câu `grade_context` hỏi lại thừa (q5-11, q5-13, q5-23,
  q5-29), là hành vi mô hình (mục "Lỗi còn lại").
- Đúng tổng hợp bỏ nhóm 5: 85/94 = 0,90 (trên 119 câu so được với cơ sở); nhóm 5 kéo tổng xuống
  vì độ đo đòi đúng cả trích dẫn lẫn con số cuối (dung sai 0,5%).
- Độ trễ (tuần tự): agent p50 23,6 s, p95 66,2 s; cơ sở p50 7,7 s, p95 13,8 s.

Dev (`compare-agent-dev-20261107-fix1-vs-dev-20261107-verify.md`, 47 câu chung) cùng chiều; dev nhỏ
nên chỉ dùng để chọn cấu hình, không lấy làm số báo cáo.

Tham khảo (không so trực tiếp; khác kho, khác câu hỏi, khác cách chấm): Magesh et al. (Stanford/Yale,
*J. Empirical Legal Studies* 2025, arXiv 2405.20362) đo các công cụ nghiên cứu pháp luật thương mại
trên hơn 200 câu luật Mỹ: Lexis+ AI trả lời đúng 65%, Westlaw AI 42%, các công cụ bịa 17–33% số câu.
CRAG (NeurIPS 2024, arXiv 2406.04744): LLM không RAG ≤ 34%, RAG đơn giản 44%, RAG thương mại tốt nhất
khoảng 63% câu trả lời không bịa. Ở đây kho đóng (khoảng 2.150 văn bản lao động) và câu hỏi do nhóm
viết, dễ hơn tra trên toàn bộ văn bản và án lệ; nhưng độ đo chặt hơn (trúng số hiệu và Điều gold,
con số trong dung sai 0,5%) và mô hình là 14B AWQ int4 trên một card 24 GB. Phần so sánh được là độ
tin cậy: agent không bịa câu không căn cứ nào (0/8) và từ chối đúng 10/10 câu ngoài phạm vi, trong khi
bản cơ sở trả lời bừa 6/10 câu ngoài phạm vi.

### Độ tin cậy: tỷ lệ trả lời sai hoặc dẫn sai căn cứ (tham khảo)

Tính gần với định nghĩa "hallucination" của Magesh et al. (câu trả lời sai hoặc dẫn sai căn cứ), trên
mọi câu hỏi của test (129): một câu là "sai" nếu trả lời mà không trích trúng Điều gold, hoặc trích
trúng nhưng con số sai (nhóm 5), hoặc trả lời câu không căn cứ, hoặc trả lời câu ngoài phạm vi. Câu
không trả lời (hỏi lại, `no_basis`, từ chối) không tính là sai.

| Hệ thống | Mô hình | Sai / tổng câu | Sai căn cứ | Sai số | Bịa (không căn cứ) | Trả lời ngoài phạm vi | Không trả lời |
|---|---|---:|---:|---:|---:|---:|---:|
| **Agent** | Qwen3-14B | **20/129 = 15,5%** | 11 | 9 | 0 | 0 | 24 |
| Agent | Qwen3-32B | 14/129 = 10,9% | 8 | 6 | 0 | 0 | 25 |
| Bản cơ sở | Qwen3-14B | 46/129 = 35,7% | 22 | 14 | 4 | 6 | 9 |

Đối chiếu: Magesh et al. ghi nhận các công cụ thương mại bịa 17–33% (Lexis+ AI khoảng 17%, Westlaw AI
khoảng 33%), GPT-4 không RAG cao hơn (khoảng 43% theo bản tóm tắt bên thứ ba); CRAG ghi nhận RAG với
GPT-4 Turbo bịa khoảng 30% ở câu khó. "Sai căn cứ" ở đây là cận trên: nhãn chỉ ghi một Điều, câu dẫn
Điều khác vẫn có thể đúng luật. Mọi trích dẫn của agent qua `verify_citations` (quote phải khớp nguyên
văn đoạn trong kho), nên agent không dẫn được văn bản hay điều luật không tồn tại. Cách viết trong báo
cáo: "tỷ lệ trả lời sai của agent (15,5%) thấp hơn mức 17–33% mà Magesh et al. ghi nhận ở các công cụ
thương mại, trên kho và bộ câu hỏi khác nên chỉ để tham khảo", không viết "agent tốt hơn Lexis+".

Mô hình của các nghiên cứu trên: Magesh et al. là sản phẩm thương mại (Lexis+ AI, Westlaw AI, Ask
Practical Law AI) và GPT-4; CRAG dùng GPT-4 Turbo và Llama 3 70B Instruct; Jurayj et al. dùng
Qwen2.5-Coder, Llama 3.3, DeepSeek-V3, GPT-4.1, DeepSeek-R1, o3. Dự án dùng Qwen3-14B AWQ tự host
(đề cương cấm API thương mại).

## So với buổi 01/11 (cùng 129 câu test, `agent-test-20261101-final-patched.jsonl`)

| | 01/11 | **07/11** |
|---|---:|---:|
| Trả lời đúng căn cứ (111 câu có căn cứ) | 95 | 95 |
| Trả lời nhưng sai căn cứ | 7 | 10 |
| Bịa câu không căn cứ | 0/8 | 0/8 |
| Từ chối đúng | 10/10 | 10/10 |
| Nhóm 2 cit R | 0,47 | 0,55 |
| Nhóm 3 cit R / P | 0,69 / 0,64 | 0,75 / 0,57 |
| Nhóm 5 số đúng | 0,28 | 0,36 |
| `clarify` | 6 | 5 |
| p50 (s) | 26,8 | 23,6 |

So từng câu (đúng tổng hợp): 9 thắng, 7 thua, p = 0,80, không khác biệt có ý nghĩa. Hai câu bug B2
nhắm tới (q3-16, q3-24) đã đúng; hai câu nhóm 3 thua (q3-20 không gọi tool lấy Điều hiệu lực của
12/2022/NĐ-CP, q3-31 chép nhãn hiệu lực làm quote) là hành vi mô hình.

## Qwen3-32B so với Qwen3-14B (deviation #69)

Cùng code, prompt, index, nhãn, reranker. Test 32B chạy `--workers 4`.

| Độ đo (test) | 32B | 14B | Thắng/thua/hòa | p |
|---|---:|---:|---:|---:|
| Đúng tổng hợp | **0,837** | 0,798 | 9/4/116 | 0,27 |
| **Số đúng nhóm 5** | **0,64** (16/25) | 0,36 (9/25) | 8/1/16 | **0,039** |
| Đúng căn cứ nhóm 5 | 0,84 | 0,68 | 6/2/17 | 0,29 |
| Không trả lời sai | 0,928 | 0,901 | 5/2/104 | 0,45 |
| Recall trích dẫn | 0,734 | 0,710 | 14/10/87 | 0,54 |
| Không bịa | 8/8 | 8/8 | | |
| Từ chối đúng | 10/10 | 10/10 | | |
| So với cơ sở, đúng tổng hợp (119 câu) | 0,824 vs 0,655 | 0,782 vs 0,655 | 26/6 (32B) | 0,001 |

| Chi phí, độ trễ | 32B | 14B |
|---|---|---|
| Card | A40 48 GB, 0,50 USD/giờ | RTX 3090 24 GB, 0,20 USD/giờ |
| Dev tuần tự p50 / p95 | 49,6 s / 124,4 s | 24,3 s / 64,6 s (chạy song song với HITL) |
| Tốc độ sinh (log vLLM, 1 yêu cầu) | khoảng 16–20 token/s | khoảng 2,5–3 lần nhanh hơn |

- 32B sửa được đúng lớp lỗi nhóm 5 của 14B: chọn tỷ lệ, nhánh điều luật (q5-03, q5-04, q5-15, q5-20)
  và hết hỏi lại thừa (q5-11, q5-13, q5-23, q5-29). Code giống hệt, nên đây là bằng chứng phần sai ở
  nhóm 5 là năng lực mô hình, không phải logic.
- Dev 32B bịa 3/5 câu không căn cứ (14B: 1/5), nhưng test không lặp lại (8/8 không bịa ở cả hai):
  dev 5 câu quá nhỏ để kết luận.
- 32B chậm khoảng 2 lần vì sinh token bị chặn bởi băng thông bộ nhớ: trọng số gấp đôi (khoảng 19 GB so
  với 9,5 GB) trên card băng thông thấp hơn (A40 696 GB/s, 3090 936 GB/s).

## Nhóm 5: vì sao điểm thấp, và liên hệ với các benchmark

Soát 15 câu tính sai của 14B (dev và test): **13 câu sai ở bước chọn quy tắc** (tỷ lệ, nhánh điều luật,
biến), 2 câu tự nhẩm không gọi `calculate` (q5-30, q5-31). Tool `calculate` tính đúng mọi biểu thức nó
nhận. Ví dụ: q5-02 hỏi làm thêm ngày nghỉ hằng tuần nhưng mô hình dùng 150% (ngày thường) thay vì
200%; q5-28 chọn sai nhánh tỷ lệ lương hưu.

Thiết kế `calculate` (mô hình viết biểu thức, bộ đánh giá an toàn thực thi) theo hướng PAL (Gao et
al., 2022, arXiv 2211.10435) và Program of Thoughts (Chen et al., arXiv 2211.12588): giao phép tính cho
máy để tránh lỗi số học; đúng như vậy, buổi này không có câu nào sai số học. Phần còn lại là bước đọc
luật để chọn quy tắc, mà các benchmark gần đây cho thấy là khó với mọi mô hình:

- **SARA / logic programs** (Jurayj, Holzenberger, Van Durme, AAAI-26, arXiv 2508.21051): mô hình dịch
  luật thuế Mỹ và tình huống sang Prolog để bộ giải chạy; khi được cho sẵn bản biểu diễn đúng của điều
  luật, mô hình làm tốt hơn hẳn, nên phần khó là dịch điều luật thành quy tắc. Tác giả đề xuất tự kiểm
  qua bộ giải và tiêu chí từ chối.
- **TaxCalcBench** (arXiv 2507.16126): các mô hình hàng đầu dùng sai bảng thuế, tính sai, xác định
  sai điều kiện được hưởng; tác giả kết luận cần thêm hạ tầng ngoài LLM.
- **DeonticBench** (arXiv 2604.04443, 04/2026): trên phần khó, không mô hình nào vượt 45% (SARA
  Numeric), kể cả sau huấn luyện tăng cường.

Kết quả 32B (0,36 → 0,64 trên cùng code) khớp nhận định này. Hướng "rules as code" (viết sẵn công
thức làm thêm giờ, trợ cấp, lương hưu thành code) **không áp dụng**: trái quyết định tool thiết kế theo
cấu trúc chung của văn bản pháp luật, và các công thức đó trùng nội dung bộ test (cùng loại thiên kiến
với ví dụ few-shot đã gỡ ngày 01/11).

Đã xét và không làm: bước kiểm tất định "số trong câu trả lời phải đến từ câu hỏi, ngữ cảnh hoặc kết
quả `calculate`". Quét dữ liệu: chỉ bắt được 2 câu (q5-30, q5-31) và chặn nhầm 1 câu đúng (q5-27, mô
hình tự sửa kết quả `calculate` sai thành đáp án đúng).

### Thí nghiệm tham khảo: Claude Haiku 5.5 trên nhóm 5 (deviation #70, ngoài số báo cáo)

Người dùng yêu cầu thử một mô hình thương mại trên đúng 25 câu tính toán của test, cùng code agent,
index, reranker (vLLM trên máy 3090), `--workers 4`: `LLM_PROVIDER_KIND=anthropic`,
`LLM_MODEL=claude-haiku-5-5`, thinking tắt, không gửi temperature/seed (mô hình không nhận) nên
không lặp lại được như vLLM. File `baseline/agent-test-g5-20261107-haiku55-w4.jsonl`, `make llm-check`
4/4. Đề cương cấm API thương mại: số này chỉ để tham khảo, không thay số chính.

| Mô hình (agent, cùng code) | Số đúng nhóm 5 | So từng câu |
|---|---:|---|
| Qwen3-14B AWQ (tự host) | 9/25 (0,36) | |
| Qwen3-32B AWQ (tự host) | 16/25 (0,64) | so với 14B: 8/1, p = 0,039 |
| Claude Haiku 5.5 (API) | 23/25 (0,92) | so với 14B: 14/0, p < 0,001; so với 32B: 7/0, p = 0,016 |
| Bản cơ sở (14B) | 9/25 (0,36) | |

Haiku 5.5 đúng mọi câu 32B đúng và thêm 7 câu (q5-07, q5-18, q5-19, q5-25, q5-27, q5-31, q5-32); đúng
căn cứ 24/25, không hỏi lại câu nào; cit P/R 0,86/0,76; p50 23,2 s. Hai câu còn sai (q5-05, q5-12, đều
tiền làm thêm giờ ban đêm) cả 14B lẫn 32B cũng sai. Công thức của 145/2020/NĐ-CP Điều 57 bị mất trong
HTML vbpl (chunk `152668:57` còn "được tính như sau: Trong đó:" rồi tới phần giải thích biến; TODO mục
#124), nên mô hình không có sẵn công thức tổng; nhưng **căn cứ vẫn có trong kho**: BLLĐ Điều 98 khoản 1
(ít nhất 150%), khoản 2 (thêm ít nhất 30% khi làm ban đêm), khoản 3 (thêm 20% khi làm thêm giờ ban đêm),
cộng lại 200% là đúng đáp án mẫu. Hai câu vẫn hợp lệ (không đổi, không bỏ), khó hơn vì phải tự ghép ba
khoản: Haiku liệt kê đủ 150% + 30% + 20% nhưng không cộng ra tổng (q5-05, `self_critique` gắn cảnh báo
chưa đầy đủ) và ra `no_basis` ở q5-12. Cùng pipeline, chỉ đổi mô hình, số đúng đi từ 0,36 lên 0,92:
phần thiếu ở nhóm 5 là năng lực đọc luật, chọn và ghép quy tắc của mô hình 14B; không phải thiết kế
agent hay tool `calculate`. Vá công thức bị mất là việc dữ liệu riêng (nhánh `fix/formula-patches`).
Chi phí ước tính (token đo trên vLLM, khoảng 58.600 token vào và 875 token ra mỗi câu, tokenizer Qwen):
khoảng 0,15–0,25 USD cho 25 câu.

## Thinking ở `agent_retrieve` (deviation #60, hướng b)

`AGENT_RETRIEVE_THINKING=true`: thinking chỉ ở vòng ReAct (chọn tỷ lệ, dựng biểu thức), `intake` và các
node ép JSON vẫn tắt; trần token 4096. Dev 49 câu, so với lượt không thinking cùng code:

| | Thinking | Không thinking |
|---|---:|---:|
| Đúng tổng hợp | 0,816 | 0,878 (1 thắng, 4 thua, p = 0,38) |
| Số đúng nhóm 5 | 3/8 | 3/8 |
| Không bịa | 3/5 | 4/5 |
| p50 / p95 (s) | 36,3 / 134,8 | 24,3 / 64,6 |
| Tổng thời gian | 46 phút | 24 phút |
| Câu mô hình không gọi tool | 4 | 0 |

Không cải thiện, chậm gần gấp đôi, cùng chiều với lượt bật thinking ở mọi node ngày 30/10. Giữ tắt
(người dùng chốt 07/11); deviation #60 chốt hướng (a).

## Hỏi lại (HITL), bộ nháp 14 câu (`citation-agent-hitl-20261107-fix1.md`)

| | Trước sửa | Sau sửa |
|---|---:|---:|
| Hỏi lại | 1/14 | 1/14 |
| Trả lời sau bổ sung | 0,79 | 0,93 |
| Đúng sau bổ sung | 0,64 | 0,79 |

Hệ thống hầu như không hỏi lại vì theo đề cương nó chỉ hỏi khi ngữ cảnh vẫn "mơ hồ" sau vòng cuối
(thiếu tài liệu); với các câu thiếu chi tiết người hỏi (loại hợp đồng, số năm...), ngữ cảnh đủ nên mô
hình trả lời liệt kê mọi trường hợp, đa số trúng nhãn. Người dùng chốt 07/11 (hướng a): giữ thiết kế,
coi trả lời đủ các trường hợp là hợp lệ, báo cáo ghi rõ hệ thống chỉ hỏi lại khi thiếu tài liệu. Bộ
câu vẫn chưa có người duyệt chéo.

## Lỗi còn lại (hành vi mô hình, không sửa; ghi vào báo cáo)

| Loại | Câu |
|---|---|
| Trích sai Điều dù ngữ cảnh có Điều đúng | q3-20, q3-28, q3-29, q1-39, q2-46 |
| `grade_context` hỏi lại thừa (hỏi về luật, chi tiết đã nêu) | q5-08 (dev), q5-11, q5-13, q5-23, q5-29 |
| Chọn sai tỷ lệ, nhánh, biến khi dựng phép tính | q5-02, q5-28, q5-33 (dev); q5-03, q5-04, q5-05, q5-12, q5-15, q5-20, q5-25, q5-32 |
| Tự nhẩm, không gọi `calculate` | q5-30 (dev), q5-31 |
| Chép nhãn hiệu lực làm quote, bị loại | q3-31 |
| Không gọi tool lấy đủ văn bản | q3-09, q3-20 |
| Tính sai lộ trình tuổi nghỉ hưu | q3-29 |

q5-08 trả lời đúng ở mọi lượt 23/10–01/11; từ #126 (tìm bằng câu độc lập trước câu con), ngữ cảnh
không còn Điều 55 NĐ 145/2020 và `grade_context` đọc "tiền lương làm thêm tối thiểu" thành "lương tối
thiểu vùng" rồi hỏi lại cả 3 vòng; `calculate` vẫn ra đúng 270.000. Qwen3-32B cùng code trả lời đúng.

## Lượt 2 (đo nhiễu)

Cùng code, `--workers 4` (độ trễ không dùng); bản cơ sở chạy cả câu ngoài phạm vi (`--include-refuse`).

| So sánh (test 129 câu) | Đúng tổng hợp | Thắng/thua/hòa | p |
|---|---:|---:|---:|
| Agent lượt 2 với lượt 1 | 0,791 / 0,798 | 1/2/126 | 1,00 |
| Cơ sở lượt 2 với lượt 1 | 0,612 / 0,605 | 1/0/128 | 1,00 |
| **Agent lượt 2 với cơ sở lượt 2** | **0,791 / 0,612** | 31/8/90 | <0,001 |

Nhiễu giữa hai lượt rất thấp (3 câu agent, 1 câu cơ sở trên 129; vLLM cố định seed, temperature 0,1).
Ở lượt 2, agent vẫn hơn có ý nghĩa ở tổng thể, nhóm 3 (13/1, p = 0,002), không trả lời câu ngoài phạm vi
(6/0, p = 0,031) và từ chối đúng (10/0); "không trả lời sai" 0,892 so với 0,802 (16/6, p = 0,052), sát
ngưỡng, không kết luận ở lượt này. Số đúng nhóm 5: agent 10/25 (lượt 1: 9), cơ sở 9/25.

## Chi phí buổi

Credit Vast 2,684 → 0,788 USD, tức khoảng **1,90 USD** cho cả buổi: RTX 3090 (0,203 USD/giờ, khoảng 6,5
giờ, mọi lượt 14B, thinking, cơ sở), A40 (0,502 USD/giờ, khoảng 2 giờ, Qwen3-32B), một máy A6000 hủy
sau vài phút vì lỗi SSH. Claude Haiku 5.5 (deviation #70) tính riêng trên tài khoản Anthropic, khoảng
0,2 USD ước tính. Đã hủy mọi máy (`vastai show instances`: không còn máy nào).
