# `eval` — đo chất lượng

**Trạng thái:** bộ kiểm thử đợt 1 (50 câu) và đo truy xuất đã chạy được (`make testset`,
`make eval-retrieval`, `make eval-plots`); đo câu trả lời, trích dẫn, từ chối chờ agent (GĐ 4, GĐ 6).

## Bộ kiểm thử

150–200 câu, chia 5 nhóm, lưu ở `data/testset/questions.jsonl`. Người viết câu hỏi làm theo
[`docs/huong-dan-viet-cau-hoi.md`](../../../docs/huong-dan-viet-cau-hoi.md) (đợt 1: 50 câu, điền bảng theo
`data/testset/questions_template.csv`).


| Nhóm | Nội dung | Đo cái gì |
|---|---|---|
| 1 | Tra cứu trực tiếp một điều khoản | truy xuất cơ bản |
| 2 | Nhiều bước: luật → nghị định / thông tư hướng dẫn | multi-hop |
| 3 | Hiệu lực và thời điểm áp dụng | lọc hiệu lực |
| 4 | Ngoài phạm vi hoặc không có căn cứ trong kho | khả năng từ chối |
| 5 | Tính toán theo công thức trong luật (khoảng 20 câu) | tool `calculate` |

Chia **dev khoảng 25% và test 75%**. Mọi ngưỡng (top_k, trọng số RRF, ngưỡng rerank) chỉ được
tinh chỉnh trên dev; báo cáo kết quả trên test, chạy một lần.

## Các module

| Module | Trạng thái | Việc |
|---|---|---|
| `testset.py` | có | `make testset`: đọc bảng câu hỏi (CSV, cột theo `docs/huong-dan-viet-cau-hoi.md`), chuẩn hóa thành `Question`, chia dev/test tất định theo id, kiểm từng nhãn có trong kho, ghi `data/testset/questions.jsonl`. Câu biến thể viết tắt (cột `bien_the_cua`, id `qX-YYv`) lấy split của câu gốc và được kiểm giống hệt câu gốc ở `gold`, `numeric_answer`, `as_of`, route và `has_basis` (`check_variants`); `make testset` in tách "160 câu độc lập + N biến thể". `read_questions(path, include_variants=False)` mặc định bỏ biến thể cho mọi lệnh đo. Cũng chứa cách nối nhãn với chunk (`CorpusIndex`, `chunk_matches`). `make testset-hitl`: bộ câu hỏi lại `questions_hitl.csv` → `questions_hitl.jsonl` (id `h<nhóm>-NN`, route `hỏi lại`, cột `chi_tiet_thieu`, `tra_loi_bo_sung`; nhãn là của câu trả lời sau khi bổ sung). `make testset-batch3`: bộ 150 câu batch 3 `questions_batch3.csv` → `questions_batch3.jsonl` (đo chính thức sau đóng băng, deviation #83; lệnh đo dùng `--split all`). `make testset-batch4`: 47 câu batch 4 (#166, đủ 75 câu mỗi nhóm) `questions_batch4.csv` → `questions_batch4.jsonl`, `--split test` gán test cho mọi câu; `eval/cv.py` tự gộp file này vào tập mặc định khi đã có. |
| `retrieval_eval.py` | có | `make eval-retrieval`: Recall@1/3/5/8, MRR, nDCG@5 theo nhóm và theo dev/test, trên ba cấu hình `semantic`, `no-rerank`, `hybrid`; ghi `docs/results/retrieval/<thời điểm>-<split>.json` kèm kết quả từng câu. |
| `retrieval_tune.py` | có | `make eval-tune`: lưới `top_k` × `rrf_k` × có/không rerank, chọn theo (R@5, MRR) trên dev, in bảng kèm số test; cache điểm rerank ở `data/processed/rerank_scores.json` để chạy lại không cần GPU (`--cache-only`); ghi `docs/results/retrieval/<thời điểm>-tune.json`. |
| `plots.py` | có | `make eval-plots`: hình Recall@5 theo nhóm và Recall@k cho báo cáo, ghi `docs/results/figures/`. |
| `compare_runs.py` | có | `make eval-compare ARGS="--a <agent.jsonl> --b <baseline.jsonl> --split test"`: so từng câu hai run trên cùng nhãn (phép khớp trích dẫn của `citation_eval.gold_found`): đúng tổng hợp, đúng căn cứ, không trả lời sai, recall trích dẫn, số đúng (nhóm 5), không bịa (câu không căn cứ), không trả lời câu ngoài phạm vi và từ chối đúng (câu ngoài phạm vi, chỉ khi cả hai run có; bản cơ sở chạy `--include-refuse` để có các câu này, nó không có route nên từ chối đúng luôn 0), đủ căn cứ (câu từ hai nhãn: trả lời và mọi nhãn có trích dẫn trúng), route đúng (chỉ run có route). Đúng tổng hợp chấm câu ngoài phạm vi bằng "không trả lời", cùng luật cho mọi cấu hình (deviation #98); từ chối đúng vẫn là độ đo riêng; mỗi ô theo nhóm có A, B, A − B, KTC bootstrap 95%, thắng/thua/hòa, p McNemar chính xác (kiểm định dấu cho recall), kết luận chỉ "hơn" khi p < 0,05. Ghi `docs/results/compare-<A>-vs-<B>.{md,json}`. |
| `cv.py` | có | `make eval-cv` (deviation #91): kiểm tra chéo 5-fold phân tầng theo (nhóm, loại câu) trên toàn bộ câu (mặc định `questions.jsonl` + `questions_batch3.jsonl`, 328 câu, bỏ biến thể), seed 42, cách chia ghi ở `data/testset/cv_folds.json` (có commit). Với mỗi run (`--run NHÃN=a.jsonl,b.jsonl`, gộp nhiều file), mọi độ đo của `compare_runs` theo nhóm: trung bình ± độ lệch chuẩn của 5 fold, tỷ lệ gộp và KTC bootstrap 95%; McNemar giữa run đầu và từng run sau. Hệ thống không học theo câu hỏi nên mỗi fold là held-out, 5-fold đo độ ổn định. |
| `repeats.py` | có | `make eval-repeats` (deviation #97): đo lặp trên `data/testset/balanced_split.json` (dev 125, test 150 câu, mỗi nhóm bằng nhau). `--run NHÃN=file[,file]` lặp lại cùng nhãn là các lượt của một cấu hình; in trung bình ± độ lệch chuẩn giữa các lượt, KTC bootstrap 95%, McNemar từng lượt với nhãn đầu. Lượt thiếu câu, hoặc câu có nhãn trong run khác testset hiện tại, thì báo lỗi. Cột "Thành phần" đọc `config` của run (agent đủ Adaptive + CRAG + Self-RAG + calculate, agent bỏ gì, RAG truyền thống, không RAG). Bảng "Theo node" (deviation #98): đúng tổng hợp, đủ căn cứ nhóm 2/3/5 và mọi câu nhiều nhãn, route đúng (Adaptive RAG), CRAG cứu được (vòng đầu `grade_log` chưa "correct", truy xuất lại, cuối cùng đúng), Self-RAG sinh lại → đúng (`critique_rounds > 0`), kèm danh sách câu số đúng nhưng nêu từ hai giá trị cùng đơn vị cần xem tay. Phần "Kích hoạt CRAG và Self-RAG theo vết" đếm trên mọi câu × mọi lượt: CRAG kích hoạt (`grade_log` có vòng chưa "correct" rồi truy xuất lại) và tỷ lệ cuối cùng đúng; Self-RAG kích hoạt (`critique_rounds > 0`, hoặc truy xuất lại sau một lần chấm "correct"), tách sinh lại / truy xuất lại, và tỷ lệ cuối cùng đúng; rồi McNemar agent với cấu hình chỉ bỏ CRAG hoặc chỉ bỏ Self-RAG trên câu kích hoạt và trên câu gắn nhãn `crag`, `self-rag` ở `techniques` của file chia. Run không ghi bản nháp đầu nên không so bản cuối với bản nháp. Tập câu khác (ví dụ `multihop_split.json`) chọn bằng `--split-file`. |
| `answer_eval.py` | có | `make eval-answers ARGS="score --file <run.jsonl>"`: chấm câu trả lời bằng judge theo `JUDGE_BACKEND` (`qwen` mặc định, `jev` cho kết quả cũ), chạy tiếp được. Lệnh con `score` (append `docs/results/judge/<run>.<backend>-<lang>.jsonl`, một dòng mỗi lần hỏi, rồi ghi `.md`; `--workers N` hỏi N câu song song), `summary` (dựng lại `.md`, không gọi judge), `compare --a --b` (trung bình riêng từng run và trên tập ghép cặp), `check` (một request, in phản hồi thô (với Qwen là JSON phán quyết) cùng chỉ số tính được và id đọc không được, thoát 1 nếu có id lỗi; không ghi file). `--ids <phiếu.csv|ids.txt>` (cho `score`, `summary`, `check`) chỉ giữ các id trong file, dùng cho bộ gán nhãn tay cùng `--repeats 3 --out-dir docs/results/judge/labelled` để không lẫn với lần chấm cả run; id không có trong run được báo một dòng cảnh báo. Câu đã chấm không lỗi thì bỏ qua khi chạy lại; câu lỗi hỏi lại đến tối đa 3 lần. |
| `citation_eval.py` | có | `make eval-citations ARGS="--file <run.jsonl>"`: precision/recall theo số hiệu + Điều (+ Khoản nếu nhãn có), phân bố 4 outcome theo nhóm, `no_basis` đúng trên câu `has_basis=false`, số đúng nhóm 5 (dung sai 0,5%, bỏ cụm "số + từ" chép lại từ câu hỏi như "8 tháng" trước khi so, deviation #82; chỉ nhận số có đơn vị của `numeric_answer` đứng ngay sau, nên số trung gian "2 x 6.000.000 =" hay "12 tháng" khi đáp án là ngày không đúng oan, deviation #98; câu số đúng mà nêu từ hai giá trị cùng đơn vị được liệt kê để xem tay, `number_review_ids`), answered có trích dẫn trong context và p50/p95 độ trễ; mục "Trả lời có chọn lọc" (câu có căn cứ: độ phủ, đúng trên câu đã trả lời, từ chối thừa; câu không căn cứ: bịa, không trả lời an toàn); mục "Hỏi lại (HITL)" khi run có câu route kỳ vọng hỏi lại (hỏi lại, đúng chi tiết thiếu theo từ khóa, trả lời và đúng sau bổ sung; chấm run của `make agent-hitl` bằng `ARGS="--file <run> --questions data/testset/questions_hitl.jsonl --split all"`). Số đúng nhóm 5 chỉ tính câu `answered`. Ghi Markdown + JSON vào `docs/results/`. |
| `judge_items.py` | có | Dựng đầu vào cho judge (deviation #79) từ file run: mỗi câu `answered` ngoài nhóm 4 thành `JudgeItem` (câu hỏi, câu trả lời, đáp án mẫu, đoạn ngữ cảnh nguyên văn lấy lại từ `chunks.jsonl` vì log chỉ giữ 1.500 ký tự; id Điều nối các Khoản, id Khoản dùng chunk Điều, không có thì dùng text log). Mỗi đoạn có dòng đầu (trích dẫn, loại văn bản, ngày ban hành, hiệu lực) và khóa `passage_keys`; dòng bị bỏ có lý do. CLI là `answer_eval.py`. |
| `sentences.py` | có | `split_sentences(text, min_chars=12)`: tách câu trả lời và đáp án mẫu thành đơn vị cho judge (mỗi đơn vị là một câu hỏi cho judge). Tất định, chỉ dùng regex: kết thúc ở `.`, `!`, `?` hoặc xuống dòng (không tách ở `;`); không cắt trong số (`1.500.000`, `0,5`), số hiệu (`13/2023/NĐ-CP`) hay sau `Điều N`/`khoản N`/`điểm x` khi từ kế tiếp bắt đầu bằng chữ số hoặc chữ thường; dòng bullet/đánh số (`-`, `•`, `1.`, `a)`, `đ)`) là đơn vị riêng, mảnh thường ngắn hơn `min_chars` hoặc bắt đầu bằng chữ thường gộp vào đơn vị trước. |
| `jev_judge.py` | có | Client TypeSafe Jev (deviation #79) và chỉ số kiểu RAGAS cho một `JudgeItem`: một request `POST {jev_base_url}/systemone` gồm state `{question, answer, reference_answer, passages, nonce}` và các câu hỏi nguyên tử (`faith_NN` Choice `supported`/`contradicted`/`not_addressed` theo câu trả lời, `recall_NN` theo câu đáp án mẫu, `prec_<key>` theo đoạn, `ac_prec_NN`/`ac_rec_NN`, `ac_conclusion`, `ac_no_contradiction`, `relevancy` là Noul; `correctness_level` là Score 5 mức, phụ). Ra Faithfulness, tỉ lệ mâu thuẫn, Context Recall, Context Precision (average precision), Answer Correctness (F1), Answer Relevancy, ngưỡng 0,5; đơn vị thiếu bị bỏ, chỉ số không có đơn vị là None, không phải 0. Backend chọn bằng `judge_backend` (`qwen` gọi `qwen_judge.py`). `judge_item(..., repeats=n)` hỏi n lần (Jev: `nonce` mới; Qwen: seed mới) rồi lấy trung bình, báo `uncertain_units` (xác suất trong [0,3; 0,7]) và `instability`; retry 429/5xx tối đa 3 lần theo `Retry-After`. Lời câu hỏi tiếng Anh mặc định, tiếng Việt chỉ để ablation. CLI là `answer_eval.py`. |
| `qwen_judge.py` | có | Backend Qwen3-32B-AWQ tự host (vLLM trên Modal `deploy/modal_judge.py` hoặc Vast) cho `jev_judge.judge_item`: cùng câu hỏi của `build_request`, một request `POST {judge_base_url}/chat/completions` mỗi lần hỏi, system nêu cách trả lời, user là JSON `{state, questions}` (bỏ `nonce`); structured output `response_format` json_schema mỗi id một trường bắt buộc (Noul boolean, Choice enum 3 lựa chọn, Score enum 0–4), thinking tắt, temperature `judge_temperature` (0), seed `judge_seed + i`. Phán quyết cứng đổi thành xác suất 1/0 dạng phản hồi Jev nên chỉ số tính y hệt; đầu ra không phải JSON hoặc bị cắt là lỗi của lần hỏi (không dừng lệnh), trường sai kiểu vào `unparsed`. |
| `judge_agreement.py` | có | Phiếu gán nhãn tay và độ đồng thuận Jev–người (deviation #79). `make judge-sheet ARGS="--file <run.jsonl> --out data/testset/judge_labels.csv"` chọn 30 câu phân tầng nhóm 1, 2, 3, 5 (tất định theo `--seed`), ghi CSV UTF-8 có BOM với `passages_excerpt` (dòng đầu + 300 ký tự mỗi đoạn), không ghi đè file có sẵn; hai người điền hai bản sao độc lập. `make judge-agree ARGS="--labels … [--labels2 …] --scores docs/results/judge/labelled/<run>.jev-en.jsonl [--scores docs/results/judge/labelled/<run>.jev-vi.jsonl]"` (file điểm của bước `score --ids … --out-dir docs/results/judge/labelled`, chạy cho cả `--lang en` và `--lang vi`) ghi `docs/results/judge/agreement.md`: kappa trọng số tuyến tính và Spearman (level argmax), Spearman (F1), kappa Cohen + độ chính xác + tỉ lệ chấp nhận sai cho faithfulness (== 1,0) và relevancy (≥ 0,5), kappa người–người, CI bootstrap; câu chưa nhãn hoặc Jev lỗi bị bỏ và được đếm. `make judge-det ARGS="--scores <điểm judge>.jsonl … --questions <file câu hỏi> … [--run-dir docs/results/baseline] --out …"` so judge (`correctness_level` >= 3 là đúng) với `đúng tổng hợp` tất định trên mọi câu judge đã chấm: độ khớp, kappa, Spearman, bảng bốn ô theo run và theo nhóm, danh sách câu lệch nhiều nhất. |
| `locustfile.py` | có | Locust (deviation #24): user ảo hỏi `POST /invoke` (hoặc `/stream`, đọc hết luồng SSE) bằng câu ngẫu nhiên của split dev, mỗi câu một `session_id` mới. Chỉ chạy trong container `locustio/locust` (`make loadtest`); không module nào import nó vì venv không cài locust. |
| `admin_traffic.py` | có | `make admin-traffic`: dựng dữ liệu thật cho trang quản trị bằng cách hỏi qua API đang chạy, không ghi gì thẳng vào database. Đăng ký 3 tài khoản thử (`nguoidung<N>.<nhãn chạy>@example.com`, mật khẩu ngẫu nhiên chỉ in ra màn hình) và hỏi tối đa 4 câu với tư cách khách; 50 câu chọn tất định theo `--seed` từ `questions.jsonl` và `questions_hitl.jsonl`: 28 câu có căn cứ (7 câu mỗi nhóm 1, 2, 3, 5), 6 câu ngoài phạm vi, 6 câu không căn cứ, 6 câu hỏi lại (5 câu trả lời bằng `clarify_reply` qua `/resume`, 1 câu bỏ dở), 2 cặp câu nối tiếp cùng phiên. Đánh giá 👍/👎 mỗi câu trả lời theo nhãn (`judge`: trích dẫn trúng Điều nhãn, từ chối đúng câu ngoài phạm vi, không trả lời câu không căn cứ), mỗi người gửi một góp ý chung. Gặp 429 thì chờ `Retry-After` rồi gửi lại. Ghi từng lượt vào `data/admin_traffic/<thời điểm>.jsonl`, in bảng loại câu × outcome thực tế; thoát 1 nếu có lượt lỗi. |
| `loadtest_report.py` | có | `make loadtest-report`: gộp `docs/results/loadtest/*-u<N>_stats.csv` thành bảng p50/p95/throughput theo số user → `docs/results/loadtest/summary.md`. |

Kết quả thô của `run_baseline` (`docs/results/baseline/*.jsonl`) và số chấm dạng JSON
(`docs/results/**/*.json`, kể cả `retrieval/*.json`) không commit từ 07/11/2026 (`.gitignore`; file của các
buổi trước cũng đã gỡ khỏi git): chỉ giữ ở máy chạy đo, trong git chỉ có báo cáo Markdown và hình. `make
eval-plots` đọc `docs/results/retrieval/*.json` nên cần chạy `make eval-retrieval` trước trên máy chưa có.

## Cách chạy

```bash
make testset                                     # CSV -> questions.jsonl, kiểm nhãn với kho
make eval-retrieval                              # ba cấu hình, cả 42 câu; hybrid mất ~40 s/câu trên CPU
make eval-retrieval ARGS="--modes semantic,no-rerank --split dev"
# Nhiều file câu hỏi + chia dev/test theo file riêng (`--split-file`, id lấy từ file thay cho trường
# `split`; id thiếu hoặc trùng giữa các file thì thoát với mã 1); tên file kết quả có thêm tên file chia
make eval-retrieval ARGS="--file data/testset/questions.jsonl data/testset/questions_batch3.jsonl data/testset/questions_batch4.jsonl data/testset/questions_multihop.jsonl data/testset/questions_nodes.jsonl --split test --split-file data/testset/node_split.json --modes semantic,no-rerank,hybrid"
# Đo bước mở rộng viết tắt (deviation #37): bộ có 160 câu độc lập + 12 biến thể. Biến thể có cột
# `bien_the_cua` (id dạng `q1-16v`, split theo câu gốc) và mọi lệnh đo mặc định bỏ chúng vì
# `read_questions` loại biến thể (nhãn chép từ câu gốc, tính vào sẽ trùng nhãn).
make eval-retrieval ARGS="--only-variants --split dev"             # có mở rộng
make eval-retrieval ARGS="--only-variants --split dev --no-abbrev" # không mở rộng
RERANKER_BACKEND=tei RERANKER_URL=http://<ip>:<port> make eval-tune   # chấm rerank trên GPU, cache điểm
make eval-tune ARGS=--cache-only                 # chạy lại lưới từ điểm đã cache, không cần reranker
.venv/bin/pip install -e ".[eval]"               # matplotlib cho bước vẽ
make eval-plots                                  # vẽ từ hai file kết quả mới nhất
make eval-plots FILES="docs/results/retrieval/A.json docs/results/retrieval/B.json"
make eval-citations ARGS="--file docs/results/baseline/dev-20261022-141447.jsonl"
# Kiểm tra chéo 5-fold (deviation #91): không có --run thì chỉ tạo/kiểm data/testset/cv_folds.json
make eval-cv
make eval-cv ARGS="--run agent=docs/results/baseline/agent-all-20261122-v11-w4.jsonl,docs/results/baseline/b3-agent-r1-20261122.jsonl --run cs=docs/results/baseline/b3-baseline-r1-20261122.jsonl --out docs/results/cv-agent-vs-cs.md"
# Đo lặp trên tập cân bằng (deviation #97)
make eval-repeats ARGS="--run agent=<seed42>.jsonl --run agent=<seed43>.jsonl --run cs=<cs-seed42>.jsonl --run cs=<cs-seed43>.jsonl --out docs/results/repeats-<nhãn>.md"
```

`citation_eval.py` đọc nhãn chuẩn từ `data/testset/questions.jsonl` và ghép theo `id`; các nhãn
được ghi trong JSONL của lần chạy chỉ dùng để báo nếu khác testset. Mỗi JSONL được chấm riêng;
báo cáo nêu số câu thiếu so với split. Precision/recall là micro-average theo citation và nhãn
điều khoản. Tỷ lệ outcome lấy mẫu số là câu chạy thành công, lỗi được tính riêng; p50/p95 gồm cả
các dòng lỗi có thời gian đo. Với `has_basis=false`, độ chính xác `no_basis` dùng nhãn testset,
không dùng trường dự đoán `has_basis` trong kết quả chạy. Cột "từ chối đúng" đếm câu
`expected_route=refuse` mà `outcome=refused`. Chấm số bỏ số hiệu văn bản và số đứng sau
Điều/Khoản/Điểm/năm... trước khi so, để đáp án nhỏ (7, 14) không đúng oan. Số kèm đơn vị bằng chữ
được đổi ra số: "28 triệu" là 28.000.000, "1,5 triệu" là 1.500.000, "500 nghìn" (hoặc "ngàn") là
500.000, "2 tỷ" (hoặc "tỉ") là 2.000.000.000; dạng ghép "1 triệu 500 nghìn" chưa gộp. p50/p95 tính
theo nearest-rank, cùng cách với `percentile` của `run_baseline`.

Chỉ số route chỉ có khi JSONL do graph agent ghi (có `route_label`, `expected_route`,
`sub_questions`): độ chính xác route (nhãn kỳ vọng lấy từ testset), ma trận nhầm lẫn, tỷ lệ câu
nhóm 2 tách ≥ 2 câu con (đề cương 3.5), và số câu `answered` mang cảnh báo "câu trả lời có thể
chưa đầy đủ" trong `warnings` (deviation #48). JSONL của graph baseline không có các trường này
nên báo cáo bỏ phần route; baseline cũng chỉ chạy câu `expected_route=retrieve`. Báo cáo phân bố
outcome của các câu được chạy và nêu các câu vắng mặt trong độ phủ.

Cách tính: đơn vị so là **nhãn** (số hiệu + Điều + Khoản nếu có), không phải chunk. Nhãn "Điều 98"
trúng nhiều chunk Khoản của Điều 98 cũng chỉ tính một lần, ở hạng chunk trúng đầu tiên; một chunk
ưu tiên tính cho một nhãn, nhãn ghi Khoản được xếp trước. Chỉ khi không còn chunk nào khác khớp thì
nhãn mới dùng chung chunk: Điều ngắn không tách xuống Khoản chứa cả Khoản 1 lẫn Khoản 2, tìm ra chunk
đó là tìm ra cả hai nhãn (nDCG chặn trên ở 1). Câu nhóm 3 truy xuất không lọc hiệu lực;
câu nhóm 4 không có nhãn nên không vào độ đo truy xuất.

## Chấm câu trả lời bằng judge (deviation #79)

Judge mặc định là Qwen3-32B-AWQ tự host (bật theo `docs/huong-dan-chay.md` mục 3.7.4: `make judge-up`
trên Modal hoặc vLLM trên máy Vast), rồi export `JUDGE_BASE_URL`, `JUDGE_MODEL`, `JUDGE_API_KEY`.
Chạy lại kết quả Jev cũ: `JUDGE_BACKEND=jev` và `TYPESAFE_API_KEY`.

```bash
export JUDGE_BASE_URL=https://<workspace>--lawrag-judge.modal.run/v1 JUDGE_API_KEY="$LLM_API_KEY"
make eval-answers ARGS="check --file docs/results/baseline/agent-test-<giờ>.jsonl"   # thử hình dạng phản hồi
make eval-answers ARGS="score --file docs/results/baseline/agent-test-<giờ>.jsonl --limit 5"
make eval-answers ARGS="score --file docs/results/baseline/agent-test-<giờ>.jsonl --workers 4"  # chạy tiếp phần còn lại
make eval-answers ARGS="summary --file docs/results/baseline/agent-test-<giờ>.jsonl"
make eval-answers ARGS="compare --a <agent.jsonl> --b <baseline.jsonl>"
```

Đầu ra: `docs/results/judge/<run>.<backend>-<lang>.jsonl` (`qwen` hoặc `jev`, không commit) và `.md`
cùng tên (commit); `compare` ghi `<a>-vs-<b>.<backend>-<lang>.md`. Hai judge không ghi đè nhau. Chỉ câu `answered` ngoài nhóm 4 được chấm, câu bỏ qua
được đếm theo lý do. Mỗi ô là `trung bình (hợp lệ/đã hỏi)`: request lỗi hay đơn vị thiếu là None,
không bao giờ là 0. Với `--repeats 1`, câu có đơn vị xác suất trong [0,3; 0,7] được hỏi lại
`jev_uncertain_repeats` lần và dòng ghi là kết quả trung bình đó (chỉ xảy ra với Jev; Qwen trả 1/0). `compare` đặt trung bình riêng
của hai run cạnh trung bình trên các câu hợp lệ ở cả hai, vì hai run trả lời tập câu khác nhau
(18/11: agent 109 câu, baseline 120).

Lưu ý Qwen: temperature 0 nên `--repeats` > 1 gần như cho cùng kết quả, mặc định hỏi một lần;
mỗi đơn vị là phán quyết cứng nên không có `uncertain_units`. Request lớn nhất khoảng 22k token
(`judge_context_chars` 40k ký tự), dưới `--max-model-len 32768` của server.

Lưu ý Jev (deviation #79): Jev không có seed hay temperature nên cùng đầu vào có thể lệch nhẹ
(mean |Δp| khoảng 1,2%); alias `jev-latest` đổi theo thời gian nên ghim `jev-1.14.0` và lưu `model`
trả về; Jev không tính toán và đọc ngày như chữ, nên số tiền nhóm 5 và ngày nhóm 3 vẫn do chỉ số
tất định đo; `correctness_level` (Score 5 mức) chỉ là chỉ số phụ, so với người theo mức argmax.

## Test

```bash
.venv/bin/pytest tests/eval -q
```

Offline: đọc dòng CSV, quy tắc từng nhóm, nối nhãn với kho giả, cách tính độ đo.
`test_admin_traffic.py` chạy `admin_traffic` trên API giả (`httpx.MockTransport`) và trên app FastAPI
thật với graph chạy LLM viết sẵn, nên kiểm được body gửi đi khớp schema mà không cần GPU.

## Mô hình chấm điểm

LLM-as-judge là **Qwen3-32B-AWQ tự host** bằng vLLM trên một card 48 GB (Modal L40S hoặc máy Vast),
đúng đề cương; người dùng quay lại phương án này ngày 14/12 (deviation #79), thay cho TypeSafe Jev
qua API dùng từ 21/11. Backend Jev giữ lại (`JUDGE_BACKEND=jev`) chỉ để chạy lại kết quả cũ.
Qwen3-32B cùng họ với Qwen3-14B của hệ thống nên có thể thiên vị câu trả lời cùng họ.

Các độ đo tất định (Recall@k, precision/recall trích dẫn, độ chính xác kết quả số) là **bằng
chứng chính**; LLM-as-judge chỉ bổ trợ.

Nhóm 5 (tính toán) không dùng context_recall và answer_correctness của judge: đáp án là con số tự
tính kèm phép tính, không có nguyên văn trong điều luật, nên hai chỉ số này phạt cả câu đúng số.
Bảng ghi "không áp dụng" và cột tổng của hai chỉ số không gồm nhóm 5 (`NOT_APPLICABLE` trong
`answer_eval.py`, deviation #82). Nhóm 5 đọc số đúng của `eval-citations` cùng correctness_level.

## Sáu cấu hình so sánh

1. Qwen3-14B không RAG
2. RAG chỉ semantic search
3. RAG hybrid + rerank, truy xuất một lần (baseline)
4. Agentic RAG đầy đủ
5. Agentic RAG bỏ self-critique hoặc bỏ multi-hop
6. Agentic RAG bỏ tool `calculate`

Tất cả chạy trên **bản self-host**, cùng một mô hình, `HITL_ENABLED=false`.
