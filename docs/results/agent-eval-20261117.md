# Buổi đo 17–18/11/2026: bảng trường hợp cho câu tính toán (deviation #72), sửa lỗi logic, bộ lọc `level`

Đo bước bảng trường hợp (`CALC_TABLE_ENABLED=true`, `agent/calc_table.py`) trên dev rồi test, sửa các lỗi
logic thấy trong log, và sửa bộ lọc `level` của tool tìm kiếm (branch riêng). So với buổi đo 07/11
(`agent-eval-20261107.md`).

Môi trường: Qwen3-14B-AWQ trên vLLM 0.11.0, một RTX 3090 thuê trên Vast; reranker bge-reranker-v2-m3 chạy
`--task score` trên cùng card. Index `2026-10-01-v10-fp152668` (v10 cộng bản vá công thức Nghị định
145/2020, chỉ có ở máy, chưa đẩy lên HF). Mọi lượt chạy `--workers 4`, nên độ trễ không dùng được.

## Các lượt chạy

| Lượt | File (`baseline/`) | Code | Ghi chú |
|---|---|---|---|
| Dev cờ tắt | `agent-dev-20261117-w4.jsonl` | `1c25a45` | `CALC_TABLE_ENABLED=false`, đo riêng hai bug `fit_context` và `passage_id` |
| Dev bảng, bản đầu | `agent-dev-20261117-calc-table-w4.jsonl` | `1c25a45` | |
| Dev bảng, sửa lần 1 | `agent-dev-20261117-calc-table-fix1-w4.jsonl` | `9e1ae08` | |
| Dev bảng + `level` | `agent-dev-20261117-calc-table-level-w4.jsonl` | `7695a83` + sửa `level` | q5-01 bị timeout gọi LLM (8 luồng chung GPU), chạy lại riêng cùng cấu hình rồi ghép vào file |
| **Dev cuối** | `agent-dev-20261118-calc-table-full-w4.jsonl` | `f3a8b29` + sửa `level` (`61bda23`) | |
| **Test bảng** | `agent-test-20261117-calc-table-w4.jsonl` | `7695a83` | |
| **Test cuối** | `agent-test-20261118-calc-table-full-w4.jsonl` | `f3a8b29` + sửa `level` (`61bda23`) | |

Hai lượt test bị dừng giữa chừng vì tìm thêm lỗi logic: `7695a83` + `level` (42/129 câu) và `3357cec` +
`level`. Số liệu của chúng không dùng. Biến thể câu dặn khi bảng bị giữ lại (`fix/calc-withheld-prompt`,
`cabd3c5`) chưa đo.

## Sửa trong buổi đo (lỗi logic, không phụ thuộc câu hỏi)

| Commit | Sửa | Bằng chứng | Rút từ |
|---|---|---|---|
| `9e1ae08` | Dữ kiện có số trong câu hỏi phải được dùng, trong công thức hay trong điều kiện | q5-10: công thức quên số giờ mà bảng vẫn đạt | dev |
| `9e1ae08` | Hệ số thập phân viết thẳng trong quote ("cộng thêm 0,4 tháng tiền lương") không bị coi là tỷ lệ | q5-33 | dev |
| `9e1ae08` | Nhận hằng logic `true`/`false` trong điều kiện | q5-21, q5-30, q2-21 | dev |
| `7695a83` | Mức tối thiểu ("ít nhất bằng 02 tháng") được đưa vào công thức qua dữ kiện cùng số | q5-21 | dev |
| `3357cec` | Nhiều trường hợp cùng khớp mà cùng một kết quả (luật và văn bản hướng dẫn nhắc lại một mức) thì chọn trường hợp đầu qua được phép kiểm 8–10; khác kết quả vẫn là lỗi | q5-28, q5-10 (dev); q5-24, q5-26, q1-31 (test) | dev, test xác nhận |
| `f3a8b29` | Giới hạn ("không quá 12 giờ") áp bằng điều kiện của trường hợp (`... <= 12`) cũng tính là đã áp | q2-39 | **test** |
| `61bda23` | `filters.level="article"` gồm cả chunk Khoản: Điều dài chỉ có chunk Khoản (1.880 Điều, khoảng 38% kho) nên trước đây biến mất khỏi kết quả; mô hình đặt bộ lọc này ở khoảng một nửa số lượt tìm kiếm | q5-10 mất Điều 55 NĐ 145/2020, q2-21 mất Điều 8 NĐ 145/2020 | dev |

**Không áp dụng:** cho "6 tháng" (đứng riêng) được đổi thành 0,5 năm như "5 năm 6 tháng" thành 5,5 (q5-18,
test). Nới ra thì bảng của q5-18 thiếu bước tính theo tỷ lệ mà vẫn đạt, ra 14 ngày thay vì 7. Quyết định này
có dùng đáp án test của q5-18. Hành vi được giữ bằng test `test_so_thang_dung_rieng_khong_doi_sang_nam`.

## Kết quả: đúng tổng hợp

Đúng tổng hợp: câu có căn cứ phải trả lời và trích trúng ít nhất một đoạn của nhãn (nhóm 5 thêm con số
đúng); câu không có căn cứ không được trả lời; câu ngoài phạm vi phải từ chối.

**Test (129 câu)**

| Lượt | Tra cứu /28 | Nhiều bước /29 | Hiệu lực /29 | Ngoài phạm vi, không căn cứ /18 | Tính toán /25 | Tổng /129 |
|---|---:|---:|---:|---:|---:|---:|
| 07/11 (`agent-test-20261107`) | 27 | 26 | 24 | 18 | 8 | 103 (79,8%) |
| 07/11 lượt 2 (`-r2-w4`) | 27 | 24 | 24 | 18 | 9 | 102 (79,1%) |
| 07/11 Qwen3-32B (`-qwen32b-w4`) | 25 | 25 | 25 | 18 | 15 | 108 (83,7%) |
| 17/11 bảng | 27 | 24 | 24 | 17 | 16 | 108 (83,7%) |
| **18/11 cuối** | 27 | 23 | 25 | 17 | 15 | **107 (82,9%)** |

**Dev (49 câu)**

| Lượt | Tra cứu /12 | Nhiều bước /16 | Hiệu lực /6 | Ngoài phạm vi, không căn cứ /7 | Tính toán /8 | Tổng /49 |
|---|---:|---:|---:|---:|---:|---:|
| 07/11 sau sửa (`agent-dev-20261107-fix1`) | 12 | 16 | 6 | 6 | 3 | 43 |
| 17/11 cờ tắt | 12 | 15 | 6 | 6 | 1 | 40 |
| 17/11 bảng, bản đầu | 12 | 16 | 6 | 6 | 3 | 43 |
| 17/11 bảng, sửa lần 1 | 12 | 16 | 6 | 5 | 5 | 44 |
| 17/11 bảng + `level` | 12 | 15 | 6 | 6 | 4 | 43 |
| **18/11 cuối** | 12 | 15 | 6 | 5 | 5 | **43** |

Kiểm định cặp (McNemar chính xác, `compare-*.md`):

- **Nhóm tính toán, test cuối so với 07/11:** 8 → 15 (thắng/thua 8/1, p = 0,039); so với lượt 2: 9 → 15
  (7/1, p = 0,070). Lượt 17/11 cho 16/25, nên mức tăng lặp lại ở cả hai lượt test.
- **Tổng, test cuối so với 07/11:** 103 → 107 (9/5, p = 0,42); so với lượt 2: 102 → 107 (9/4, p = 0,27).
  Chưa có ý nghĩa thống kê.
- **Test cuối so với 17/11:** 107 so với 108 (5/6, p = 1,0), là nhiễu.
- Qwen3-14B có bảng trường hợp đạt ngang Qwen3-32B trên pipeline 07/11 (108/129, tính toán 15/25).

## Câu đổi kết quả

- **Test cuối so với 07/11 lượt 2.** Thắng: q2-45, q3-20, q5-03, q5-05, q5-15, q5-16, q5-23, q5-25,
  q5-29. Thua: q2-11, q2-39, q4-22, q5-27.
- **Test cuối so với 17/11.** Thắng: q3-16, q3-20, q5-23, q5-24, q5-26. Thua: q2-11, q3-31, q5-04, q5-07,
  q5-11, q5-18. Đã kiểm: bản sửa giới hạn (`f3a8b29`) chỉ làm thay đổi bảng của q2-39; bản sửa trùng trường
  hợp (`3357cec`) chỉ nhận các dòng cùng kết quả. Các câu tính toán thua là do mô hình chép bảng khác giữa
  hai lần chạy, không do bản sửa.
- **Dev cuối so với 07/11.** Thắng: q5-02, q5-08, q5-28, q5-30. Thua: q2-21, q4-08, q5-01, q5-10.

## Nhóm tính toán: những gì còn lại

- **Phép kiểm không bắt được công thức thiếu bước.** Bảng đạt nhưng ra số sai: q5-07 (test cuối) chỉ tính số
  ngày thâm niên (2), quên 12 ngày cơ bản; q5-18 (test cuối) thiếu bước tính theo tỷ lệ (14 thay vì 7).
  Không phải lỗi code mà là giới hạn của thiết kế: phép kiểm xác nhận từng dòng chép đúng luật, không xác
  nhận công thức đủ bước.
- **Lỗi chép bảng thường gặp khi bảng bị giữ lại** (lượt 17/11, dev và test): `passage_id` không phải đoạn
  chứa quote (q5-10, q5-28, q5-27); số mà câu hỏi nhắc lại từ luật không được tách thành dữ kiện (q5-21,
  q5-19, q5-23); điều kiện hay công thức viết bằng chữ hoặc dùng if/else (q5-01, q5-31, q2-43); chép trùng trường hợp từ
  nhiều văn bản mà khác kết quả (q5-28, q5-23, q5-27).
- **Khi bảng bị giữ lại, câu trả lời có lúc tự báo "không đủ căn cứ"** dù luật có trong ngữ cảnh (q5-33
  dev, q5-24 test 17/11), hoặc tự nêu lý do không có thật như "thiếu thông tin" (q5-01 dev). Biến thể câu
  dặn `cabd3c5` nhắm vào chỗ này nhưng chưa đo.
- **Nhiễu giữa hai lần chạy:** q5-04, q5-07, q5-11, q5-18 đúng ở 17/11 mà sai ở 18/11, cùng cấu hình bảng.
  Chênh 1–2 câu giữa hai lượt không có ý nghĩa.

## Lưu ý: nhóm nhiều bước và hiệu lực (khoảng 83%), cần kiểm lại

Hai nhóm này chưa có thay đổi nào nhắm vào. Nhóm 2 dao động 23–26/29 qua các lượt test, nhóm 3 là 24–25/29.
Mười câu sai ở test cuối:

| Câu | Kết quả | Văn bản nhãn trong ngữ cảnh | Văn bản được trích | Nhận xét |
|---|---|---|---|---|
| q2-11 | đúng nội dung (6 ngày) | BLLĐ, NĐ 145/2020 | 7/LĐTBXH-TT | trích thông tư cũ, ghi chú hiệu lực nói "nay đã hết hiệu lực". Soát lại: bản sửa `level` (đúng) để lộ chunk Khoản `9604:II:2` của TT 7/LĐTBXH-TT (1995) ở lượt tìm đầu, rerank xếp đầu (0,989, BLLĐ Điều 113 0,958), bảng tính chép trường hợp từ đoạn đó và câu trả lời chỉ trích đoạn của bảng; 07/11 và 17/11 đoạn này bị `level="article"` che |
| q2-22 | đúng nội dung (40 triệu) | không | 39/2009/TT-BLĐTBXH | BLLĐ Điều 47, NĐ 145 Điều 8 có trong kết quả lượt tìm thứ hai nhưng rerank xếp sau các thông tư 2000–2009 (chỉ 39/2009 có ghi chú hiệu lực), nên không vào ngữ cảnh |
| q2-24 | `no_basis` | BLLĐ Điều 46, NĐ 145 Điều 8 | | soát lại: quote ghép hai đoạn nên bị loại là đúng, nhưng lý do loại nói "quote là phép tính" vì có "1/2 năm", lượt sinh lại không được gợi ý câu nguyên văn và trượt tiếp; **bug**, sửa ở `fix/eval-20261118-findings` |
| q2-29 | trả lời | BLLĐ, NĐ 145/2020 | 7/LĐTBXH-TT | như q2-11 |
| q2-39 | đúng nội dung (1 giờ) | TT 18/2021, BLLĐ Điều 107 | TT 18/2021 Điều 6 | đúng văn bản, sai Điều (nhãn là Điều 5). Soát lại: từ 17/11 lượt tìm đầu không đặt bộ lọc nào (07/11 đặt `level="article"`, vô tình loại Phụ lục II), các ví dụ Phụ lục II (`153297:pl2:1–3`) đẩy Điều 5 khỏi top 10; Điều 6 khoản 1 chỉ là giới hạn 12 giờ, không phải căn cứ, nhãn giữ nguyên; 07/11 được tính đúng vì trích Điều 5 dù trả lời sai "3 giờ" |
| q2-46 | đúng một nửa | TT 25/2022 (phụ lục) | văn bản "Không số" | không lấy được Luật ATVSLĐ Điều 23 |
| q3-09 | **sai** (nói Luật BHXH 2024) | không | NĐ 115/2015, NĐ 157/2025 | không lấy được Điều hiệu lực (58/2014 Điều 124, 41/2024 Điều 140). Soát lại: lượt tìm có `as_of` 30/06/2025 nên Luật 41/2024 (hiệu lực 01/07/2025) bị lọc đúng, nhưng chính Điều hiệu lực của nó là bằng chứng cần có; tìm kiếm chỉ ra thông tư, nghị định |
| q3-28 | đúng nội dung (62 tuổi) | không | BLLĐ Điều 169 | soát lại: NĐ 135/2020 bị ẩn khỏi kho vì **bug** đọc câu chữ (NĐ 158/2025 Điều 44 chỉ cho vài khoản của NĐ 135/2020 hết hiệu lực, cạnh mã 12 sai của nguồn được tin); BLLĐ Điều 169 khoản 2 (ghi thẳng "đủ 62 tuổi đối với lao động nam vào năm 2028") cũng là căn cứ hợp lệ nhưng nhãn giữ nguyên (phát hiện từ trace test) |
| q3-29 | **sai** (60 tuổi 3 tháng) | không | BLLĐ Điều 169 | soát lại: NĐ 135/2020 bị ẩn như q3-28; BLLĐ Điều 169 khoản 2 có trong ngữ cảnh và ghi thẳng "đủ 60 tuổi đối với lao động nữ vào năm 2035", mô hình đọc nhầm sang mức của nam năm 2021 (60 tuổi 03 tháng); nhãn giữ nguyên như q3-28 |
| q3-31 | `no_basis` | 58/2014 Điều 124 (thiếu 41/2024 Điều 140) | | có Điều hiệu lực của luật cũ mà vẫn báo không đủ căn cứ. Soát lại: mô hình đoán số hiệu sai ("45/2014/QH14", "45/2024/QH14"), tool báo không thấy mà không gợi ý văn bản gần đúng; Luật 41/2024 bị `as_of` lọc như q3-09 |

Những điểm cần xem (soát lại trace ngày 18/11, cột "Nhận xét" ở trên đã ghi nguyên nhân):

1. **Trích văn bản cũ dù văn bản hiện hành có trong ngữ cảnh** (q2-11, q2-29, q2-22). `filter_validity` chỉ
   ghi chú các văn bản này ("nay đã hết hiệu lực", "có thể đã được thay"), không loại khỏi ngữ cảnh. Soát lại:
   61/129 câu test cuối có đoạn mang ghi chú "cần kiểm hiệu lực" trong ngữ cảnh, 10 câu trích đoạn đó, 3 câu
   (q2-11, q2-29, q5-18) trích nó thay cho nhãn có trong ngữ cảnh; dev 0/49. Trước PR #135, BLLĐ cũng mang ghi
   chú (mục 2), nên mô hình không có căn cứ để ưu tiên BLLĐ. Không loại hẳn được (Điều 57 khoản 2 Luật
   64/2025/QH15: văn bản quy định chi tiết có thể vẫn còn hiệu lực). Ưu tiên đoạn không có ghi chú khi xếp ngữ
   cảnh là thay đổi thiết kế, chờ đo PR #135 rồi người dùng quyết.
2. **Ghi chú "dữ liệu hiệu lực của 45/2019/QH14 trên nguồn mâu thuẫn; cần người dùng kiểm lại" có ở 80/129
   câu test cuối.** Soát lại: cờ chỉ do quy tắc "history từng ghi hết hiệu lực toàn bộ" (gateway ghi `HHL`
   tháng 01 và 03/2026 rồi sửa tháng 05/2026); trạng thái hiện tại khớp cạnh quan hệ. Đã bỏ quy tắc này khỏi
   cờ (PR #135, 457 → 420 văn bản gắn cờ); chưa đo.
3. **Câu hỏi hiệu lực theo ngày.** q3-28, q3-29 là **bug** dữ liệu: NĐ 135/2020 (lộ trình tuổi nghỉ hưu) bị
   coi là bị NĐ 158/2025 thay toàn bộ và bị ẩn; sửa ở `fix/eval-20261118-findings` (17 văn bản cùng hoàn
   cảnh, 4 văn bản hết bị ẩn sau khi soát câu chữ). q3-09, q3-31 còn lại: `as_of` lọc đúng luật chưa có
   hiệu lực nhưng làm mất luôn Điều hiệu lực của nó; tool không gợi ý khi mô hình đoán sai số hiệu. Cả hai
   là thay đổi thiết kế, chưa làm.
4. **Có căn cứ trong ngữ cảnh mà báo `no_basis`.** q2-24 là **bug** của lý do loại quote (phân số "1/2 năm"
   bị coi là phép tính), đã sửa; q3-31 như mục 3.
5. **Nhãn q3-28, q3-29 giữ nguyên** (người dùng chốt 18/11). BLLĐ Điều 169 khoản 2 cũng là căn cứ hợp lệ nhưng phát hiện từ trace test; thêm vào nhãn thì q3-29 trả lời sai ("60 tuổi 03 tháng") vẫn được chấm đúng, vì nhóm 1–4 chỉ chấm trích dẫn. Ghi vào hạn chế của nhãn.
6. **q2-39** không phải bug (xem bảng); nhãn giữ nguyên.

## Hạn chế và công bố

- **Có bản sửa rút từ log test.** `f3a8b29` lấy từ q2-39; `3357cec` được xác nhận trên q5-24, q5-26; quyết
  định không nới q5-18 dùng đáp án test. Điểm test của các câu đó không còn khách quan. Cần bộ câu tính toán
  held-out (mục trong `TODO.md`) để đo lại.
- **Ví dụ trong prompt trùng bộ kiểm thử** ("12 triệu đồng là 12000000, 75 phần trăm là 0.75, 5 năm 6 tháng là 5.5" trong `prompts/calc_table.md`; `don_gia * 150% * so_gio`, `139264:98:1` trong mô tả tool `calculate`): số liệu của buổi đo này chạy với các ví dụ đó. Đã đổi trong vòng sửa cuối 18/11, cùng "0,5%" của `agent_retrieve.md` và `139264:25` của mô tả `get_document`.
- Chạy `--workers 4`, có lúc 8 luồng chung một GPU: độ trễ không dùng được; một timeout ở dev đã được chạy lại.
- Index `fp152668` chỉ có ở máy, chưa đẩy lên HF.

## Việc tiếp theo

- Đo biến thể câu dặn `cabd3c5` trên dev, rồi held-out, rồi test.
- Soạn bộ câu tính toán held-out, do người chưa xem trace soạn, nhãn từ văn bản luật.
- Áp PR #135 và `fix/eval-20261118-findings` vào kho (`make process && make knowledge && make load-db &&
  make index-payload`, tag index mới), rồi đo trên dev như biến thể riêng.
- Vòng sửa cuối rồi đóng băng (người dùng chốt 18/11): soát toàn bộ trace 18/11, cả câu chấm đúng; ngoài các bug ở trên không thấy lỗi logic nào khác (trích dẫn bị loại oan 0, đoạn đã chết hay bị thay trong ngữ cảnh 0, `as_of` lệch nhãn 0, chấm số nhóm 5 khớp). Bản khóa thêm `cabd3c5` và đổi các ví dụ prompt trùng bộ kiểm thử. Mục 1 và mục 3 ở trên không sửa, ghi vào hạn chế; nhóm 1–3 chưa chấm nội dung câu trả lời (cần judge).
- Đổi số ví dụ trong `prompts/calc_table.md`.
