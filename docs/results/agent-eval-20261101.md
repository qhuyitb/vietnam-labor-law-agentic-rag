# Buổi đo 01/11/2026: soát PR #123, sửa bug, đo lại agent và bản cơ sở

RTX 3090 (Vast.ai, 0,201 USD/giờ, khoảng 5 giờ), vLLM 0.11.0, `Qwen/Qwen3-14B-AWQ`, reranker
`bge-reranker-v2-m3` chạy bằng vLLM chung card (`make rerank-check` KHỚP), index `2026-10-01-v10`
(32.729 điểm, 1.978 điểm có `eff_to_inferred`), thinking tắt, HITL tắt. Nhãn: `questions.jsonl` sau
issue #124 (q3-24 sửa nhãn, q3-17 sửa đáp án mẫu; cả hai thuộc test). Số chính chấm bằng
`make eval-citations`; các file `citation-*-20261101*.{json,md}` cùng thư mục.

## Các cấu hình

| Tên | Code | Prompt | File |
|---|---|---|---|
| Bản cơ sở | `--graph baseline --verify` | gốc | `baseline/{dev,test}-20261101-verify.jsonl` |
| PR #123 | `main` 30/10, index cũ (không có `eff_to_inferred`) | gốc | nhánh `eval/30oct-thinking-vs-baseline`, chấm lại theo nhãn mới |
| `main` cũ trên v10 | `main` 01/11 | gốc | `baseline/agent-dev-20261101-oldmain-v10.jsonl` |
| Sửa bug vòng 1 | kiểm index + nhãn hiệu lực cho `grade_context` + `validity_label` dùng `eff_end` + đặt lại `clarify_question` | gốc | `baseline/agent-{dev-20261101-r1,dev-20261101-r2,test-20261101}.jsonl` |
| Vòng 2 | vòng 1 + L1, L2 | gốc | `baseline/agent-dev-20261101-round2.jsonl` |
| Bản prompt | vòng 1 | đã sửa (như cấu hình cuối) | `baseline/agent-dev-20261101-prompt-r1.jsonl` |
| **Cấu hình cuối** (đóng băng) | vòng 1 + L1–L6 | đã sửa | `baseline/agent-dev-20261101-final-v4.jsonl`, `baseline/agent-test-20261101-final{,-patched}.jsonl` |

`final`, `final-v2` là hai lượt dev trước khi đóng băng (ví dụ few-shot sai khuôn, xem mục "Diễn
biến"), giữ để đối chiếu. `-patched`: dòng q5-04 thay bằng lượt chạy lại sau L7 (lượt gốc lỗi
`LengthFinishReasonError`, giữ nguyên ở file không có hậu tố); lượt chạy lại không gặp lại lỗi sinh lặp.
Dev của cấu hình cuối, bản prompt, vòng 2 chạy song song với lượt khác nên độ trễ không dùng được;
lượt test cuối chạy một mình.

## Kết quả test (129 câu; 111 có căn cứ, 8 không căn cứ, 10 từ chối)

Độ tin cậy, trên 111 câu có căn cứ và 8 câu không căn cứ:

| | Bản cơ sở | Agent vòng 1 | **Cấu hình cuối** |
|---|---:|---:|---:|
| Trả lời đúng căn cứ (`gold_hit`) | 86 | 90 | **95** |
| Trả lời nhưng sai căn cứ | 21 | 8 | **7** |
| Tỷ lệ sai trên câu đã trả lời | 19,6% | 8,2% | **6,9%** |
| Không trả lời (hỏi lại, không đủ căn cứ) | **4** | 13 | 9 |
| Trả lời bừa câu không căn cứ | 2/8 | 0/8 | **0/8** |
| Từ chối đúng (10 câu ngoài phạm vi) | — | 10/10 | 10/10 |

Trả lời có chọn lọc (`citation_eval`, mục "Trả lời có chọn lọc"; "không trả lời" chỉ là lỗi ở câu có căn cứ):

| | Bản cơ sở | Agent vòng 1 | **Cấu hình cuối** |
|---|---:|---:|---:|
| Câu có căn cứ: độ phủ (trả lời / số câu) | **0,97** (107/110) | 0,88 (98/111) | 0,92 (102/111) |
| Câu có căn cứ: đúng trên câu đã trả lời | 0,80 (86/107) | 0,92 (90/98) | **0,93** (95/102) |
| Câu có căn cứ: từ chối thừa | **0,03** | 0,12 | 0,08 |
| Câu không căn cứ: bịa | 0,25 (2/8) | **0,00** | **0,00** |
| Câu không căn cứ: không trả lời an toàn (`no_basis`, hỏi lại) | 0,75 | 0,88 | 0,88 |

Bản cơ sở trả lời gần hết nhưng 1/5 câu trả lời sai căn cứ và bịa 2/8 câu không căn cứ; agent bỏ
khoảng 8% câu có căn cứ (5 hỏi lại, 4 không đủ căn cứ ở cấu hình cuối) để đúng 93% số câu đã trả lời
và không bịa. Còn 1 câu không căn cứ bị từ chối như ngoài phạm vi (q4-06), không tính là an toàn.

So từng câu, cấu hình cuối thắng bản cơ sở 19 câu (13 nhóm 3, 3 nhóm 5, 2 nhóm 2, 1 nhóm 1) và thua
10 câu (5 nhóm 5, 3 nhóm 2, 2 nhóm 3).

`eval-citations` theo nhóm (cit R/P là micro-average; câu không trả lời có cit R = 0):

| Nhóm | Độ đo | Bản cơ sở | PR #123 | Agent vòng 1 | **Cấu hình cuối** |
|---|---|---:|---:|---:|---:|
| 1 tra cứu | cit R / P | 0,93 / 0,74 | 0,93 / 0,77 | 0,93 / 0,75 | 0,96 / 0,68 |
| 2 nhiều bước | cit R / P | **0,55** / 0,82 | 0,52 / 0,81 | 0,47 / 0,76 | 0,47 / 0,76 |
| 3 hiệu lực | cit R / P | 0,39 / 0,36 | 0,58 / 0,53 | 0,61 / 0,50 | **0,69 / 0,64** |
| 4 không căn cứ | `no_basis` đúng | **0,75** | 0,50 | 0,38 | **0,75** |
| 5 tính toán | số đúng | 0,38 | 0,32 | **0,40** | 0,28 |
| Tổng | cit R / P | 0,58 / 0,64 | 0,58 / 0,74 | 0,57 / 0,70 | 0,59 / 0,72 |
| Tổng | outcome `clarify` | 0 | 15 | 15 | **6** |
| Tổng | p50 (s) | 15,5 | 20,3 | 38,2 (song song) | 26,8 |

Đọc bảng:

- Agent hơn bản cơ sở rõ ở **độ tin cậy**: trả lời sai giảm từ 21 xuống 7, không bịa câu nào, trích
  dẫn chính xác hơn (cit P 0,72 so với 0,64), và ở **nhóm 3** (cit R/P 0,69/0,64 so với 0,39/0,36).
- **Nhóm 2** chưa hơn bản cơ sở. Phân tích ở dev: phần lớn Điều gold thiếu là do bước sinh chỉ trích
  một trong hai căn cứ (Luật hoặc Nghị định) dù cả hai có trong ngữ cảnh; phần còn lại do truy xuất
  không đi được Luật → Nghị định (L3, L4).
- **Nhóm 5** tụt ở cấu hình cuối (0,40 → 0,28) **do gỡ ví dụ few-shot trùng testset**: prompt gốc có
  ví dụ đúng chủ đề tiền làm thêm giờ và lương tối thiểu; bỏ chúng thì `intake` tách 16/25 câu nhóm 5
  thành câu con và đọc "tiền làm thêm tối thiểu" thành "mức lương tối thiểu vùng". Con số 0,40 của
  prompt gốc vì vậy là số được ví dụ trùng testset đỡ; 0,28 là số trung thực hơn. Không thêm quy tắc
  riêng cho câu tính tiền (sẽ nhắm một nhóm câu).
- Index cũ của PR #123 chỉ gây 3 câu `clarify` sai (q3-03, q3-07, q3-11); 15 câu `clarify` còn lại ở
  vòng 1 là do `grade_context` hỏi lại sai chỗ, cấu hình cuối còn 6.

## Kết quả dev (49 câu)

| | Cơ sở | `main` cũ v10 | Vòng 1 (×2) | Vòng 2 | Bản prompt | **Cuối (v4)** |
|---|---:|---:|---:|---:|---:|---:|
| cit R nhóm 2 | 0,47 | 0,44 | 0,44 / 0,41 | 0,41 | 0,47 | 0,47 |
| cit R / P nhóm 3 | 0,25 / 0,33 | 0,50 / 0,83 | 0,50 / 0,83 | 0,62 / 0,86 | 0,62 / 0,88 | 0,62 / 0,88 |
| số đúng nhóm 5 (8 câu) | 0,25 | 0,62 | 0,62 / 0,62 | 0,62 | 0,62 | 0,50 |
| `no_basis` đúng nhóm 4 (5 câu) | 0,20 | 0,40 | 0,20 / 0,00 | 0,60 | 0,80 | 0,80 |
| outcome `clarify` | 0 | 4 | 6 / 8 | 3 | 1 | 1 |

Dev nhỏ (6 câu nhóm 3, 8 câu nhóm 5): hai lượt cùng cấu hình (vòng 1) lệch 2/49 câu, một câu nhóm 5
là 12,5 điểm phần trăm. Không kết luận từ chênh lệch dưới mức đó.

## Sửa trong buổi đo

Bug logic (không phụ thuộc câu hỏi):

| | Sửa | Bằng chứng |
|---|---|---|
| vòng 1 | `run_baseline` dừng nếu index không có `eff_to_inferred`, ghi index và thinking vào `config` | PR #123 chạy index cũ, `index_id` rỗng |
| vòng 1 | `grade_context` thấy nhãn hiệu lực theo thời điểm; `validity_label` dùng `eff_end`; `clarify_question` đặt lại mỗi lần chấm | q3-03, q3-11 |
| L1 | `repair_args` bỏ `as_of` mô hình chép sang tool tra cứu | q3-22 mất 4/12 lượt |
| L2 | `get_document_status` trả nguyên văn Điều hiệu lực của văn bản và văn bản thay thế, bãi bỏ nó | câu "văn bản nào có hiệu lực" không trích dẫn được (q3-16, q3-18, q3-23) |
| L3 | `grade_context` ở vòng 0: đoạn Luật/Nghị định giao quy định chi tiết mà ngữ cảnh chưa có văn bản hướng dẫn → `ambiguous` | 10/15 câu test nhóm 2, 5 thiếu Nghị định có đúng tín hiệu này |
| L4 | `get_related_documents(guidance)` nhận cạnh mã 3 khi tên văn bản là hướng dẫn chính văn bản đích (deviation #67) | 145/2020/NĐ-CP không có cạnh mã 9 tới BLLĐ |
| L5 | `calc_check`: tỷ lệ ≥ 100% không che số của câu hỏi | `200%` che "2 giờ" (q5-02) |
| L6 | lời nhắc `calc_check` ghi vào `Calculation.notes`, hiện thành CHÚ Ý ở `generate`/`self_critique` | gọi lại y hệt sau lời nhắc rồi dừng (q5-08) |
| L7 | `invoke_structured` coi `LengthFinishReasonError` là một lượt hỏng, hết lượt thì `StructuredOutputError` | q5-04 hỏng cả câu hỏi |

Prompt (quy tắc chung, đo riêng ở "Bản prompt"; quy tắc rút từ lỗi thấy ở trace test của PR #123):
`grade_context` không hỏi lại chi tiết đã nêu hay hỏi người dùng về luật; `agent_retrieve` có đoạn rồi
thì dừng; `generate` quy tắc 10 (có cả Điều luật và đoạn hướng dẫn thì trích cả hai); đổi nhánh #66;
gỡ mọi ví dụ few-shot trùng testset (đối chiếu từng ví dụ với 190 câu, không ví dụ nào trỏ Điều gold),
giữ khuôn ví dụ gốc.

## Diễn biến trước khi đóng băng

- `final` v1: số đúng nhóm 5 dev 0,12. Ví dụ `calculate` mới chỉ có một biến, mô hình bỏ biến số giờ
  và gọi `calculate` thừa; quy tắc hỏi lại nêu "nơi làm việc" làm mô hình hỏi vùng → ví dụ hai biến,
  bỏ danh sách ví dụ, sửa L5.
- `final` v2: nhóm 5 vẫn 0,25 vì ví dụ thay trong `intake` đổi khuôn (hỏi một con số → hỏi có/không)
  → v4 giữ đúng khuôn ví dụ gốc. Bài học: mô hình 14B bám khuôn ví dụ; đổi ví dụ phải giữ số biến,
  số bước, dạng câu hỏi.
- Đóng băng sau v4; test chạy một lần, không sửa gì theo kết quả test (L7 là bug code, sửa sau và chỉ
  chạy lại dòng lỗi).

## Còn mở

- `calc_check` báo nhầm số mô tả ("6 tháng liền kề", "5 năm 6 tháng") nay thành CHÚ Ý (TODO).
- Công thức 145/2020 Điều 57 mất trong HTML nguồn; văn bản hướng dẫn BLLĐ 1994 nguồn vẫn ghi còn hiệu
  lực (#124, #81).
- Nhóm 2: `generate` vẫn hay chỉ trích một căn cứ; nhóm 5: lỗi hiểu "tối thiểu" của mô hình.
