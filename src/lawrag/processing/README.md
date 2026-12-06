# `processing` — biến đổi dữ liệu và chỉ mục

Các bước làm sạch, phân tích cấu trúc, chunking và nạp tri thức đọc `data/raw`, ghi `data/processed`
và không sửa dữ liệu nguồn. Riêng lệnh `generate_article_metadata.py` gọi LLM cấu hình trong `.env`
để sinh metadata; kết quả được lưu riêng, có hash và có thể chạy tiếp sau gián đoạn.

## Các module

| Module | Việc |
|---|---|
| `cleaner.py` | Chuẩn hóa Unicode NFC, gộp khoảng trắng, bỏ ký tự điều khiển C0 của nguồn, bỏ đoạn trùng liền kề, bỏ style/script/ảnh, thu chuỗi chấm điền mẫu về `…`. Bảng nội dung thành dòng `\| ô \| ô \|` đúng chỗ (bỏ bảng quốc hiệu, bảng ký tên; bảng dàn trang một cột thì gỡ khung). Giữ nguyên `id` và `class` của thẻ. Chữ của đoạn và ô bảng lấy bằng `inline_text` như trình duyệt hiển thị: thẻ inline liền nhau nối liền (nguồn hay tách một chữ ra nhiều `<strong>`/`<span>`), dấu cách chỉ ở chỗ nguồn có khoảng trắng, ở ranh giới thẻ khối / ô / `<br>`, và giữa dấu câu với chữ cái của hai node liền nhau. |
| `parser.py` | Tách Phần / Chương / Mục / Điều / Khoản / Điểm. Hai đường đi, chọn tự động. |
| `chunker.py` | Chunking phân cấp parent-child, gắn chuỗi ngữ cảnh, metadata và hiệu lực cấp Điều. |
| `scope.py` | Luật lọc phạm vi kho lúc đọc: loại văn bản địa phương và văn bản trôi sang lĩnh vực khác theo đường đi trong `discovered.jsonl`. Raw giữ nguyên. |
| `pipeline.py` | Lệnh chạy cả ba bước trên cho các văn bản trong phạm vi (`make process`). |
| `generated_metadata.py` | Đọc cache metadata, kiểm tra hash nguyên văn và bỏ qua dữ liệu lỗi thời. |
| `generate_article_metadata.py` | Lệnh gọi LLM sinh tiêu đề/tóm tắt cho Điều thiếu tiêu đề (`make generate-article-metadata`). Prompt nằm ở `agent/prompts/article_metadata.md`. |
| `relations.py` | Chuẩn hóa cạnh quan hệ văn bản, gắn nhãn từ bảng mã, tra được hai chiều. `diagram_names` và `external_documents` lấy tên, số hiệu của văn bản ở đầu cạnh mà kho không nạp từ `name` trong `/diagram` đã tải. |
| `validity.py` | Suy hiệu lực cấp Điều và phát hiện mâu thuẫn trong dữ liệu hiệu lực của nguồn; suy văn bản bị thay thế (cạnh mã 12 hoặc câu chữ, đi hết chuỗi thay thế); suy ngày hết hiệu lực khi nguồn để trống (`inferred_eff_to`); cảnh báo B, C (`validity_hints`). |
| `text_relations.py` | Đọc câu "thay thế / bãi bỏ / ... hết hiệu lực" kèm số hiệu trong văn bản mới, ra quan hệ cả văn bản, từng Điều/Khoản, hoặc `partial` (chỉ đụng Điểm, Phụ lục, cụm từ...) (deviation #50). Hàm thuần, không gọi mạng. |
| `formula_patches.py` | Vá công thức vbpl để dạng ảnh nhúng (cleaner bỏ) hoặc không có: mỗi `FormulaPatch` là công thức gõ lại từ bản chính thức (PDF đã ký, Công báo) kèm nguồn, trang, người gõ, người duyệt; `parse_document` chèn công thức ngay sau câu neo trước khi làm sạch, nên chunk, PostgreSQL và tool đều thấy; câu neo không khớp đúng một lần thì dừng. Raw giữ nguyên. `make formula-audit` liệt kê chunk "…tính như sau:" theo sau là "Trong đó" hoặc hết đoạn và mọi ảnh nhúng trong kho, ghi bảng việc cần vá kèm link vbpl. Đã vá 145/2020/NĐ-CP Điều 56, 57 (deviation #71). |
| `validity_overrides.py` | Ngoại lệ duyệt tay cho lỗi metadata hiệu lực đã đối chiếu văn bản (Luật BHXH 41/2024; cạnh thay thế NĐ 235/2026 → NĐ 111/2022), áp lúc đọc, raw giữ nguyên. |
| `definitions.py` | Trích bảng thuật ngữ từ điều "Giải thích từ ngữ". |
| `knowledge.py` | Lệnh dựng ba bảng tra cứu trên (`make knowledge`). |
| `indexer.py` | Đọc `chunks.jsonl`, sắp theo độ dài, embedding BGE-M3 dense + sparse theo lô, upsert vào Qdrant (`make index`); `--resume` nạp tiếp sau khi dừng; `--payload-only` (`make index-payload`) chỉ ghi lại payload khi metadata đổi mà chữ embedding không đổi, kiểm khớp trước khi ghi; `--sync` (`make index-sync`, bước cuối của DAG Airflow) chỉ embedding chunk mới hoặc đổi chữ, xóa point thừa rồi ghi lại payload, dừng trước khi ghi nếu quá `--max-embed` chunk (mặc định 2.000). `--chunk-id <id>` chỉ embedding và upsert một chunk; `--doc-id <id>` embedding lại mọi chunk của một văn bản và xóa point cũ của văn bản đó không còn trong `chunks.jsonl` (đổi chữ có thể làm Điều bị tách xuống Khoản, như sau khi vá công thức). Hình dạng collection lấy từ `storage/qdrant.py`, mô hình qua protocol `Embedder` của `retrieval/embedder.py`. Lỗi mạng khi gọi Qdrant (timeout, đứt kết nối) thì thử lại 3 lần, chờ 5/10/15 s; timeout mỗi request là `QDRANT_TIMEOUT_S`. |
| `loader.py` | Dựng lại từ `data/raw` bằng đúng các hàm của `pipeline` và `knowledge`, rồi thay sáu bảng kho tri thức trong PostgreSQL trong một transaction (`make load-db`). Có thể nhận đường dẫn cache metadata qua `--generated-metadata`; mặc định dùng cache trong `data/processed`. `article_id` = `{doc_id}:{số Điều}` (số lặp thì thêm `@<thứ tự>`), trùng `chunk_id` trong Qdrant; cùng bộ lọc phạm vi với `pipeline`. |
| `validity_roll.py` | Cập nhật nhãn hiệu lực cấp văn bản theo ngày thật (`make validity-roll`, deviation #94): `not_yet_in_force` có `eff_from` ≤ hôm nay thành `in_force`; `in_force`/`expired_partial` có `eff_to` ≤ hôm nay thành `expired_total`. Chỉ dùng ngày nguồn ghi, quyết định từ mã gốc `eff_status_code` nên chạy lại là idempotent; ghi payload Qdrant (mọi point của văn bản) rồi `documents` (`eff_effect`, `eff_status_name`), giữ `eff_status_code`. Không đụng `chunks.jsonl`, không roll cấp Điều. Task cuối DAG; API tự roll lúc khởi động và 00:01 mỗi ngày (`VALIDITY_ROLL_ENABLED`). |
| `stats.py` | Thống kê kho từ `chunks.jsonl`, `scope.jsonl` và số file trong `data/raw/docs`: phễu văn bản, văn bản theo loại và thập kỷ, số Điều, chunk theo cấp, độ dài chunk (ký tự và token ước lượng 3 ký tự một token), tỷ lệ `generated_title`, tỷ lệ theo hiệu lực. Chỉ đọc, ghi `docs/notes/corpus-stats.md` (`make corpus-stats`). |

## Phạm vi kho

`discover` đi theo quan hệ văn bản tới 3 bậc, và càng xa càng trôi khỏi lĩnh vực lao động: 598
văn bản gom được, trong đó có nghị định về trái phiếu, Luật Đất đai, 37 văn bản của HĐND/UBND
(deviation #14). Trường lĩnh vực của gateway để "Chưa phân loại" ở 366/598 văn bản nên không lọc
theo lĩnh vực được. Độ sâu trong `discovered.jsonl` cũng không phải mức liên quan mà là thứ tự
BFS tình cờ tìm thấy: danh sách "văn bản hướng dẫn" của Bộ luật Lao động trên vbpl thiếu cả
Nghị định 145/2020, nên nghị định này chỉ được tìm thấy qua đường vòng 3 bậc. `scope.py` vì thế
xét hai luật **giữ lại** trước, rồi mới lọc theo **đường đi**; luật đầu tiên khớp là quyết định:

| `rule` | Quyết định | Luật |
|---|---|---|
| `excluded_manual` | loại | id có trong `data/testset/excluded_ids.txt` (người duyệt tay, mỗi dòng một id, `#` là chú thích) |
| `local` | loại | cơ quan ban hành là HĐND hoặc UBND |
| `not_normative` | loại | nguồn không phân loại là văn bản quy phạm pháp luật (công văn, "văn bản khác", sắc lệnh cũ chưa phân loại, văn bản hợp nhất); đề cương 2.3. Không áp cho văn bản có trong `document_list.csv` |
| `listed` | giữ | có trong `data/testset/document_list.csv`, bất kể vai trò |
| `labor_title` | giữ | tiêu đề có từ khóa lĩnh vực (`lawrag.domain`, dùng chung với `discover`: lao động, tiền lương, bảo hiểm xã hội, việc làm, công đoàn, an toàn vệ sinh lao động, hưu trí, kỹ năng nghề...; tên "Bộ Lao động - Thương binh và Xã hội" và các cụm tình cờ "vị trí việc làm", "lao động công ích", "Huân chương/Anh hùng Lao động" không tính) |
| `relation` | giữ | `discovered.jsonl` ghi `relevance=guidance` (hướng dẫn một văn bản lõi), hoặc `basis` (lấy luật lao động làm căn cứ) mà số hiệu có `LĐTBXH` |
| `basis_review` | loại, chờ duyệt | `relevance=basis` do cơ quan khác ban hành: trộn văn bản lõi (TT 46/2016/TT-BYT, NĐ 43/2021) với nghị định chỉ liệt kê Bộ luật Lao động trong phần căn cứ; giữ văn bản nào thì thêm id vào `document_list.csv` |
| `not_discovered` | loại | có trong raw nhưng không còn trong `discovered.jsonl` (văn bản của lần gom cũ); không áp khi chưa có `discovered.jsonl` |
| `too_deep` | loại | depth lớn hơn `SCOPE_MAX_DEPTH` (mặc định 2) |
| `law_as_guidance` | loại | Luật/Bộ luật mà nguồn ghi là "hướng dẫn thi hành" luật khác (mã 9), nhiễu của nguồn |
| `parent_not_guidance` | loại | chỉ đi tiếp từ luật gốc và văn bản hướng dẫn; con của luật sửa đổi, bãi bỏ, bị thay thế thì loại |
| `parent_out` | loại | văn bản cha đã bị loại |
| `path` | giữ | không luật nào ở trên khớp |

Văn bản cũ đã bị bãi bỏ hoặc thay thế vẫn giữ, vì `filter_validity` cần chúng. Từ khóa cố ý không
có "giáo dục nghề nghiệp", "dạy nghề": 7 văn bản nhóm này đang bị loại, muốn giữ thì thêm id vào
`document_list.csv`. Trên snapshot 24/09/2026 (discover có danh mục, deviation #18): giữ 2.156/2.912 văn bản
(`labor_title` 1.903, `path` 139, `relation` 91, `listed` 23), 32.694 chunk. Snapshot 23/09/2026
(chỉ đi theo quan hệ, 3 bậc): 127/598. Quyết định cho từng văn bản ghi ở `data/processed/scope.jsonl`; **soát cả danh sách bị
loại**, không chỉ danh sách được giữ, vì lần đầu đã loại nhầm 48 văn bản lao động do tin vào độ sâu.
`make knowledge` dùng cùng bộ lọc cho hiệu lực cấp Điều và thuật ngữ; `relations.jsonl` giữ cả
đồ thị.

## Parser đi hai đường

**Đường chính — đọc class.** Văn bản mới trên gateway đã được nguồn gắn sẵn cấu trúc: mỗi đoạn là
một thẻ `<p>` có id UUID và class `prov-part`, `prov-chapter`, `prov-section`, `prov-article`,
`prov-clause`, `prov-item`. Đây là bộ xương do chính nguồn dựng, chính xác hơn mọi regex.

**Đường dự phòng — regex "Điều N."** cho văn bản cũ (HTML thường, bọc `<div>`, không có class).
Mọi Điều lấy bằng đường này được đánh dấu `from_fallback_parser=True`, và số văn bản đi đường dự
phòng được đếm và in ra để biết mà soi kỹ.

Hai điều parser **không** làm, vì làm là sai:

- Không đoán số Điều khi tiêu đề không có số. Có văn bản cũ ghi trống chữ "Điều". Khi đó parser
  giữ thứ tự xuất hiện làm khóa và ghi cảnh báo, thay vì tự điền số.
- Không tự sửa khi số Điều nhảy cóc. `check_article_numbers()` chỉ báo cáo, người quyết định.

Ở đường dự phòng, đoạn dạng "N." chỉ mở Khoản mới khi hợp lý (`_plausible_clause`, P9): không có
chữ số dính liền sau dấu ("375.000 đồng", "2.1."), nội dung mở đầu bằng chữ số thì số phải bằng
Khoản trước cộng 1 ("305. 621 đồng x 192%" là phép tính), và số không vượt số lớn nhất đã gặp quá 3.
Đoạn bị từ chối nối vào Khoản đang đọc, không mất chữ.

**Phần đuôi văn bản** (deviation #15). Sau Điều cuối còn khối chữ ký, phụ lục và đôi khi cả văn
bản ban hành kèm theo, đều không gắn class. Không nhận biết thì chúng dính vào Điều cuối (từng có
chunk 62 nghìn ký tự). Parser tách ra như sau:

| Gặp đoạn | Xử lý |
|---|---|
| `Nơi nhận:`, `KT. BỘ TRƯỞNG`, `TM. CHÍNH PHỦ`, `TL.`, `TUQ.`, `Q.` | khối chữ ký, bỏ tới khi gặp phụ lục |
| `Phụ lục`, `PHỤ LỤC II`, `Phụ lục số 02` (đoạn ngắn, phần sau nhãn trống, viết hoa hoặc mở ngoặc) | mở một `ParsedAppendix` mới |
| `QUY CHẾ` / `QUY ĐỊNH` / ... viết hoa, vài đoạn sau là `(Kèm theo ...)` | văn bản kèm theo, cũng là một `ParsedAppendix`; có "Điều N." bên trong thì ghi cảnh báo |
| khối gắn class `prov-*` | tin theo nguồn, quay về phần thân văn bản |

Khi đã ở phần đuôi, đường regex không nhận "Điều N." nữa, vì mẫu biểu trong phụ lục hay chứa
"Điều 1." của một quyết định mẫu.

Một cái bẫy đã gặp và đã chặn: câu bắt đầu bằng chữ "Phần" (ví dụ "Phần tiếp theo của khoản hai")
từng bị nhận nhầm là tiêu đề Phần. Nay tiêu đề bắt buộc phải có ký hiệu thứ tự đi kèm
("Chương I", "Mục 1", "Phần thứ nhất").

## Chunker

Đơn vị chunk mặc định là **một Điều**, đúng đề cương mục 3.1. Chỉ khi Điều dài quá ngưỡng mới
tách xuống từng Khoản, và khi đó mỗi chunk Khoản giữ `parent_id` trỏ về Điều cha để bước sinh câu
trả lời lấy lại được toàn văn.

Ngưỡng tính bằng **ký tự** (mặc định 3000) chứ không bằng token, vì đếm token cần tokenizer của
mô hình embedding mà bước này phải chạy được khi chưa tải mô hình. 3000 ký tự tiếng Việt rơi vào
khoảng 1000 token, còn rất xa giới hạn 8192 của BGE-M3; ngưỡng này để tránh chunk quá loãng chứ
không phải để tránh tràn.

Phụ lục thành chunk `level="appendix"`, `metadata.appendix_label` là nhãn ("Phụ lục I", "Văn bản
kèm theo"), không có số Điều, id dạng `<doc_id>:pl<n>`. Phụ lục dài hơn ngưỡng thì cắt theo ranh
giới đoạn, các phần có id `<doc_id>:pl<n>:<i>` và cùng `parent_id`. Phụ lục có thể chỉ là mẫu
biểu nên retrieval lọc được theo `level`. Bảng trong phụ lục được giữ thành dòng `| ô | ô |` như bảng trong Điều. Văn bản ban hành kèm theo có Điều thì mỗi Điều một chunk phụ lục, số Điều nằm trong `appendix_label`.

**Văn bản cũ không có Điều** (deviation #17): thông tư, thông tư liên tịch trước khoảng 2005 chia
theo mục La Mã "I., II.". Parser coi mỗi mục La Mã là một đơn vị (`metadata.unit="section"`, số mục
ở `article_number`, trích dẫn "Mục II", đơn vị con là "Điểm 1"). Không có mục La Mã thì cả phần
thân là một đơn vị (`unit="body"`), đơn vị con là các mục "1.", "1-", "1/"; văn bản viết liền không
đánh số (từ 300 ký tự) thì cả văn bản là một đơn vị. Văn bản có Điều thì `unit="article"`.

**Đoạn dẫn:** Điều bị tách xuống Khoản mà có chữ đứng trước Khoản đầu tiên (câu dẫn, các điểm
a, b trước khoản 1, đề mục "A." của văn bản cũ) thì đoạn đó thành chunk `<article_id>:dau`,
`level="clause"`, không có `clause_number`, trích dẫn là cả Điều. Trước 2026-10-05 đoạn này không vào
chunk nào (357 Điều, khoảng 163 nghìn ký tự). Chunk này không có dòng riêng trong bảng `clauses`.

**Cắt an toàn:** chunk Điều hoặc Khoản dài hơn `OVERSIZE_CHARS` (9000 ký tự, khoảng 3000 token), ví
dụ khoản chứa danh mục biểu mẫu không có tiêu đề "Phụ lục", bị cắt theo ranh giới đoạn thành các
mảnh 3000 ký tự, id `<chunk_id>~<i>`, `parent_id` trỏ về Điều hoặc Khoản gốc.

Lỗi của nguồn mà parser chịu được và cách xử lý: `docs/notes/parser-issues.md` (P1–P9), test ở
`tests/processing/test_parser_source_defects.py`.

`chunk_id` phải duy nhất vì Qdrant lấy nó làm id điểm, trùng là ghi đè im lặng. Luật sửa đổi trích
lại nhiều Điều, mỗi Điều có khoản 1, 2, nên số Khoản lặp; gặp số đã dùng thì khóa thêm hậu tố
`@<thứ tự>` (trước khi sửa, 251 id bị trùng, mất khoảng 860 chunk).

Mỗi chunk mang chuỗi ngữ cảnh `Tên văn bản > Chương > Mục > Điều N. Tên điều`. Chuỗi này chỉ được
nối vào trước nội dung khi embedding (`Chunk.embedding_text`), **không** trộn vào trường `text`.
Tách hai trường để không bao giờ trích dẫn nhầm phần ngữ cảnh tự thêm thành nội dung điều luật.

## Hiệu lực cấp Điều và mâu thuẫn dữ liệu

`effStatus` của nguồn chỉ nói trạng thái cả văn bản. Với văn bản "hết hiệu lực một phần" thì
`effTo` rỗng và không trường nào nói Điều nào đã chết. `validity.py` ghép hai nguồn và ghi rõ
nguồn nào vào cột `source`:

| Nguồn | Độ tin | Ghi chú |
|---|---|---|
| `history[].expiryProvisions` | chắc chắn | Nguồn nói thẳng "Khoản 3, Điều 9, Chương II". Chỉ khoảng một phần tư văn bản có. |
| Cạnh quan hệ chiều vào mã 1/5/6/10/11/12 | suy luận | Biết ai tác động, chưa biết vào Điều nào. |

Hai cái bẫy của `history` đã xử lý: `createdDate` chỉ là ngày pháp lý khi `createdBy` là `Job`
(dòng do `Admin` nhập mang thời điểm gõ dữ liệu), và mã có hậu tố `HHL1P1..4` chỉ tin phần tiền tố.

Mã "một phần" (`HHL1P*`, `TNHL1P`) nói về **cả văn bản**. Với chính điều khoản được nêu tên trong
`expiryProvisions` thì sự kiện là trọn vẹn: `HHL1P3` kèm "Điều 12, Chương III" nghĩa là Điều 12 đã
hết hiệu lực, nên `effect` của dòng đó là `expired_total` (ngưng một phần thành `suspended`), còn
`status_code` giữ nguyên mã gốc. Trước 2026-10-07 dòng này mang `expired_partial`, mà bộ lọc mặc
định coi `expired_partial` là còn dùng được, nên 291 chunk đã chết vẫn lọt vào kết quả.

Hai giới hạn của quy tắc trên (2026-10-07, `validity.provision_effect`), giữ `effect` "một phần"
của cả văn bản thay vì nâng lên trọn vẹn:

- Chuỗi nêu tới **Điểm** ("Điểm c, Khoản 1, Điều 5", văn bản 113253): chỉ một Điểm chết, Khoản 1
  và Điều 5 vẫn sống. Dòng vẫn ghi số Điều, số Khoản, nhưng `effect` là `expired_partial`, nên chunk
  vẫn qua bộ lọc mặc định và Khoản đó không vào `expired_clauses`.
- Chỉ nâng với mã đã kiểm chứng (`PROMOTING_CODES`: `HHL1P`, `HHL1P3`, `TNHL1P`). `HHL1P1`, `HHL1P2`,
  `HHL1P4` chưa rõ chữ số cuối nghĩa gì nên giữ `expired_partial` (deviation #33).

Trên snapshot 2026-10-01 hai giới hạn này đưa 46 chunk (11 Điều, 35 Khoản, 14 văn bản) trở lại
tìm kiếm mặc định và bỏ 51 mục sai khỏi `expired_clauses`.

Bảy phép kiểm tra mâu thuẫn, **chỉ đánh dấu chứ không sửa dữ liệu**, vì nguồn là cơ quan nhà nước.

Một ngoại lệ có kiểm soát (2026-10-07): văn bản nguồn ghi còn hiệu lực nhưng có cạnh **mã 12**
("được thay thế") chiều vào, **và** văn bản thay thế có trong kho, đang còn hiệu lực hoặc hết hiệu
lực một phần, thì `make process` gắn `superseded_by_doc_id` cho mọi chunk của nó (`validity.superseded_by`);
bộ lọc mặc định loại chunk đó. `eff_status_code` và `eff_effect` vẫn giữ đúng nguồn, `validity="all"`
vẫn thấy. Không dùng mã 1 ("bị bãi bỏ", có thể chỉ một phần), không dùng khi văn bản thay thế ngoài
kho hoặc đã hết hiệu lực (cạnh của nguồn cũng có lúc sai, deviation #4), không dùng khi `effTo` ở
tương lai, không dùng khi hai văn bản có cạnh mã 12 trỏ vào nhau, không dùng khi văn bản thay thế
ban hành trước văn bản bị thay (ngày ban hành, thiếu thì ngày có hiệu lực; thiếu ở một bên thì vẫn
tin cạnh). Các ca đó chỉ mang cờ mâu thuẫn. `make load-db --doc-ids` tính quy tắc này trên cả kho
nên văn bản thay thế không cần nằm trong `--doc-ids`. Snapshot 2026-10-01: 65 văn bản bị loại theo quy tắc này,
14 văn bản có cạnh mã 12 chỉ mang cờ. Lý do: eval 2026-10-07 thấy văn bản loại này chiếm ~18% chỗ
trong top 8 (`docs/notes/retrieval-results.md`).

**Câu chữ của văn bản mới** (2026-10-23, deviation #50). Cạnh nguồn thiếu ở nhiều văn bản (NĐ
38/2022 thay NĐ 90/2019, NĐ 153/2016 thay NĐ 122/2015 đều không có cạnh) và mã 1 không nói bãi bỏ
cả văn bản hay vài Điều. `text_relations.py` đọc chính văn bản mới: số hiệu mở đầu một vế câu ngay
sau "thay thế" / "bãi bỏ", hoặc đứng trước "hết hiệu lực", hoặc mở đầu một mục dưới dòng dẫn "Bãi bỏ
toàn bộ ... sau đây:". Phần giữa động từ và số hiệu trống thì là cả văn bản; chỉ có Điều/Khoản thì
là một phần (Điểm, Phụ lục, Mẫu, cụm từ bỏ qua); có chữ khác thì không nhận; "trừ ..." thì không trọn
(`whole_except`, chỉ báo cáo). Số hiệu nằm trong phần mô tả của văn bản khác không nhận. Quan hệ cả
văn bản dùng như cạnh mã 12, qua cùng các rào (văn bản nói câu đó phải có hiệu lực hoặc đã hết hiệu
lực, không phải chưa có hiệu lực; ban hành sau), rồi **đi hết chuỗi thay thế** tới văn bản cuối:
`superseded_by_doc_id` của NĐ 122/2015, 141/2017, 157/2018, 90/2019 giờ đều là NĐ 293/2025. Quan hệ
một phần thành sự kiện cấp Điều/Khoản `source="text"`, `event_date` là ngày ghi trong câu ("kể từ
ngày 01/7/2025") hoặc ngày có hiệu lực của văn bản nói câu đó ("kể từ ngày Nghị định này có hiệu
lực"), `is_legal_date=False` vì là ngày suy ra. Giữa số hiệu và "hết hiệu lực" có "tiếp tục" hay
"(cho) đến khi" thì không nhận: "Điều 4 NĐ 30/2016 tiếp tục thực hiện cho đến khi Luật Việc làm hết
hiệu lực" là giữ NĐ 30/2016, "hết hiệu lực" là của Luật (review #133; đo trên 2.313 văn bản raw
26/11: bỏ đúng 1 quan hệ, không thêm quan hệ nào). Snapshot hiện có (23/10): 546 quan hệ (expire
233, repeal 171, replace 112, repeal_provisions 25, whole_except 5), văn bản bị loại 63 → 126, chunk
có hiệu lực riêng cấp Điều/Khoản 291 → 345, chunk trong tìm kiếm mặc định 18.759 → 17.922. Danh sách
để soát tay: `data/processed/text_relations.jsonl` (mỗi dòng kèm câu làm bằng chứng).

**Hai rào cho cạnh thay thế** (2026-10-27, deviation #63, `docs/notes/eff-to-review.md`):
- Số hiệu không có năm trùng giữa nhiều văn bản (102/NQ-CP năm 2018 và 2020, 58/CP năm 1996 và
  1997). Câu ghi ngày ngay sau số hiệu ("số X ngày 03 tháng 7 năm 2020") mà năm lệch năm ban hành của
  văn bản trong kho thì `text_relations` không nhận; số hiệu tự chứa năm của câu thì vẫn nhận
  (`same_document`). Snapshot 26/10: bỏ 6 cạnh, cả 6 là trùng số hiệu.
- Cạnh mã 12 mà câu chữ của chính văn bản nguồn chỉ bãi bỏ vài Điều hoặc "trừ ..." thì không coi là
  thay cả văn bản (`partial_in_text`; 74/2025/QH15 → 38/2013/QH13, 18/2023/TT-BCT → 09/2017/TT-BCT).

**Câu chữ chỉ đụng một phần văn bản** (2026-11-18, sau buổi đo 18/11). NĐ 158/2025 có cạnh mã 12 tới NĐ
135/2020 (lộ trình tuổi nghỉ hưu) nhưng Điều 44 chỉ cho khoản 2 Điều 3, khoản 1 và 3 Điều 7, khoản 2
Điều 8 và Phụ lục III hết hiệu lực. Mục c) mở đầu bằng "Khoản 2 Điều 3; ... của Nghị định số
135/2020/NĐ-CP" chứ không bằng số hiệu nên bị bỏ qua, `partial_in_text` không có gì để dựa, cạnh sai
được tin và cả NĐ 135/2020 bị ẩn (q3-28, q3-29 không lấy được Điều 4). Nay:
- mục dưới dòng dẫn mở đầu bằng Điều/Khoản thành `repeal_provisions` (dòng dẫn "thay thế" thì `partial`);
- câu chỉ nhắc phần không phải Điều/Khoản (Điểm, Phụ lục, Mục, Bảng, cụm từ trong ngoặc kép, "một số
  điều", "một phần") thành loại `partial`: không Điều nào chết, chỉ để không tin cạnh mã 12;
- "các điểm a, b khoản 1 Điều 8" không còn bị đọc thành cả khoản 1 Điều 8.
Snapshot 01/10: quan hệ 544 → 604 (partial 51, repeal_provisions 9), văn bản bị coi là bị thay thế 120
→ 116 (NĐ 135/2020, TT 37/2018/TT-BCT, TT 12/2020/TT-BCT, TT 37/2021/TT-BLĐTBXH, đã soát câu chữ cả
bốn). Vòng sửa cuối (18/11) đọc thêm: danh sách nối bằng ";" dùng chung "hết hiệu lực" của vế cuối dòng (vế nói còn hiệu lực thì không), phần có tên riêng ("Bảng 3 tỷ lệ tổn thương ... tại"), phần của văn bản đính kèm ("các yếu tố ... trong Tiêu chuẩn ... ban hành kèm theo"), dòng không đánh mục chen giữa danh sách, số đứng trơ nối tiếp Điều hay Khoản ("Điều 9, 10, 11"), Điểm viết tách bằng dấu phẩy ("điểm d, khoản 2 Điều 4"). Snapshot 01/10: quan hệ 604 → 651, văn bản bị coi là bị thay thế 116 → 117 (hết bị ẩn: QĐ 3733/2002/QĐ-BYT, TTLT 28/2013/TTLT-BYT-BLĐTBXH; nay bị thay đúng văn bản thay thật: NĐ 38/2020, NĐ 52/2014, NĐ 196/2013). Còn sót đã biết: số Điều cuối danh sách kèm vị trí ("... và 234 Mục 5 Chương XIV của") bị bỏ qua.

**Ngày hết hiệu lực suy ra** (2026-10-27, deviation #63). `superseded_by_doc_id` trỏ tới văn bản cuối
chuỗi, nhưng văn bản hết hiệu lực vào ngày văn bản thay **trực tiếp** có hiệu lực, và nguồn hay để
trống `effTo` của văn bản đã bị thay. `inferred_eff_to` suy ngày đó cho văn bản đã chết (bị thay, hoặc
nguồn ghi hết hiệu lực toàn bộ) mà nguồn để trống: ngày ghi thẳng trong câu chữ ("hết hiệu lực kể từ
ngày 01 tháng 7 năm 2024"), không có thì ngày có hiệu lực sớm nhất của văn bản thay trực tiếp (cạnh mã
12 hoặc câu chữ cả văn bản, qua cùng các rào), và phải sau ngày có hiệu lực của chính văn bản. Ghi ở
trường riêng `eff_to_inferred` (kèm `eff_to_inferred_by`), không ghi đè `eff_to` của nguồn. Snapshot
26/10: 126/201 văn bản đã chết thiếu `effTo` có ngày suy ra; NĐ 122/2015, 141/2017, 157/2018, 90/2019
hết ngày 01/01/2017, 01/01/2019, 01/01/2020, 01/07/2022. Soát mẫu 20 văn bản: 18 đúng, 2 sai do cạnh
đầu vào (đã chặn bằng hai rào và `validity_overrides`).

**Cảnh báo B, C** (`validity_hints`, chỉ cảnh báo, không loại): (B) có văn bản cùng loại, cùng cơ
quan, tên gần trùng (Jaccard từ ≥ 0,8, bỏ tên văn bản sửa đổi và cùng một văn bản đăng hai id), ban
hành sau và đang có hiệu lực; (C) văn bản hướng dẫn (cạnh mã 9) một văn bản nay đã hết hiệu lực hoặc
đã bị thay thế, trừ khi văn bản đang xét thuộc chế độ mới: có hiệu lực từ ngày văn bản kia hết hiệu
lực trở đi, hoặc chính nó thay văn bản kia (69/2020/QH14 với 72/2006/QH11, 338/2025/NĐ-CP với Luật
Việc làm 2013; trước 06/12 các văn bản này bị gắn cờ nhầm, `rerank` xếp chúng xuống cuối). Cạnh "căn
cứ ban hành" (mã 3) thử rồi bỏ vì quá nhiễu (196 cảnh báo, phần lớn văn bản còn dùng). Snapshot
23/10: 223 văn bản (B 75, C 173); sửa 06/12 trên cùng kho: 212 văn bản (B 76, C 162), ghi ở `data/processed/validity_hints.jsonl`,
trường `validity_hint` của chunk và cột `documents.validity_hint`; `filter_validity` biến nó thành
ghi chú "cần kiểm hiệu lực", `get_document_status` thêm dòng "CẦN KIỂM". TT 19-LĐTBXH/TT năm 1990 vẫn
không bắt được: chỉ có cạnh "căn cứ" (mã 3) tới văn bản đã chết.

Ngoại lệ đã đối chiếu: cạnh thay thế `179273 -> 175027` và metadata HHL/effTo của Luật BHXH
41/2024 bị gateway gán sai phạm vi. Điều 54 Luật Việc làm 74/2025 chỉ làm hết hiệu lực Luật Việc
làm 38/2013 đã được sửa đổi theo Luật 41/2024. Raw giữ nguyên; `processing/validity_overrides.py`
điều chỉnh trạng thái/cạnh trong bước diễn giải và giữ các dòng Admin sai khỏi sự kiện hiệu lực.

`make process` gọi `build_validity` cho từng văn bản rồi truyền kết quả vào `chunk_document`, nên
bốn trường sau có sẵn trong payload Qdrant, không phải tra bảng lúc truy xuất:

| Trường của chunk | Ý nghĩa |
|---|---|
| `article_eff_effect` | hiệu lực riêng của Điều hoặc Khoản này. `None` nghĩa là **theo cấp văn bản**, không phải "còn hiệu lực" |
| `repealed_by_doc_id` | văn bản đã sửa hoặc bãi bỏ điều khoản này |
| `expired_clauses` | các Khoản đã hết hiệu lực nằm trong chunk cả Điều (Điều không tách xuống Khoản). Chunk vẫn được giữ vì Khoản khác còn sống; node `filter_validity` và `generate` dùng để cảnh báo |
| `superseded_by_doc_id` | văn bản cuối chuỗi đã thay thế cả văn bản này (quy tắc ở trên); có thì bộ lọc mặc định loại |
| `eff_to_inferred`, `eff_to_inferred_by` | ngày hết hiệu lực suy ra khi nguồn để trống `eff_to`, và văn bản thay trực tiếp cho ra ngày đó; `filter_validity` lọc theo thời điểm bằng `eff_to or eff_to_inferred` (`Passage.eff_end`) |
| `validity_hint` | cảnh báo B, C ở trên; không ảnh hưởng bộ lọc |
| `validity_conflict` | cờ cấp văn bản, bật cho mọi chunk của văn bản có dữ liệu hiệu lực mâu thuẫn ở hiện tại (`check_conflicts`); lần nhập sai đã được sửa trong history (`check_review_notes`) chỉ ghi vào `validity_conflicts.txt`, không bật cờ |

Bốn quy tắc gán đã cài trong `chunker.py` và có test ở `tests/processing/test_chunk_validity.py`:

1. Sự kiện ghi ở cấp Điều áp cho mọi Khoản của Điều đó. Chiều ngược lại thì không: "bãi bỏ khoản 3
   Điều 60" không nói gì về khoản 1.
2. Một Điều dính nhiều sự kiện thì lấy mức nặng nhất, theo thứ tự còn hiệu lực < chưa có hiệu lực
   < hết hiệu lực một phần < hết hiệu lực toàn bộ.
3. Sự kiện suy từ cạnh văn bản sửa đổi (`source="amending_edge"`) **không** được gán cho Điều nào,
   vì nó chỉ biết ai tác động chứ không biết tác động vào đâu. Gán bừa sẽ đánh dấu sai cả văn bản.
4. Khoản chết trong một Điều ngắn (cả Điều là một chunk) không làm chunk đó bị loại; số Khoản ghi
   vào `expired_clauses`. Điều dài đã tách xuống Khoản thì chunk của Khoản chết tự mang hiệu lực riêng.
Hai phép trong đó sinh ra từ lỗi thật đã gặp: một Luật hết hiệu lực toàn bộ sau chưa đầy 400 ngày
(ca Luật Bảo hiểm xã hội 41/2024), và history từng ghi hết hiệu lực toàn bộ rồi sửa lại (ca Bộ
luật Lao động 2019). Phép thứ hai chỉ là ghi chú để duyệt, không bật cờ `validity_conflict`: trạng thái
hiện tại đã khớp cạnh quan hệ, mà cờ trên Bộ luật Lao động thành ghi chú "cần kiểm lại" ở khoảng 60%
câu hỏi (buổi đo 18/11).

## Cách chạy

```bash
make process     # làm sạch, tách cấu trúc, chunk -> chunks.jsonl
make knowledge   # quan hệ, hiệu lực cấp Điều, thuật ngữ -> 3 bảng + danh sách mâu thuẫn
make corpus-stats # thống kê kho (văn bản, Điều, chunk, độ dài, hiệu lực) -> docs/notes/corpus-stats.md
make index       # embedding chunks.jsonl bằng BGE-M3 -> collection Qdrant
make index-payload # chỉ ghi lại payload, giữ vector (metadata đổi, chữ embedding không đổi)
make index-sync   # chỉ embedding chunk mới/đổi chữ trên CPU, xóa point thừa, ghi payload (≤ 2.000 chunk)
make load-db     # văn bản, Điều, Khoản, quan hệ, hiệu lực, thuật ngữ -> PostgreSQL
make validity-roll # nhãn hiệu lực cấp văn bản theo hôm nay (giờ VN) ở PostgreSQL + Qdrant
                 #   ARGS="--dry-run --today 2026-12-20": chỉ in văn bản sẽ đổi nhãn
make reindex     # cả bốn bước trên nối nhau, index chạy với --recreate
```

Dạng đầy đủ và các cờ:

```bash
.venv/bin/python -m lawrag.processing.pipeline
.venv/bin/python -m lawrag.processing.pipeline --doc-ids 139264 175027
.venv/bin/python -m lawrag.processing.pipeline --limit 20
.venv/bin/python -m lawrag.processing.pipeline --max-article-chars 4000
.venv/bin/python -m lawrag.processing.pipeline --max-depth 3      # nới luật lọc độ sâu
.venv/bin/python -m lawrag.processing.pipeline --all-docs         # bỏ lọc phạm vi

.venv/bin/python -m lawrag.processing.indexer                  # upsert, chạy lại không sinh bản trùng
.venv/bin/python -m lawrag.processing.indexer --limit 50       # chạy thử vài chunk
.venv/bin/python -m lawrag.processing.indexer --recreate       # xóa collection cũ rồi nạp lại từ đầu
.venv/bin/python -m lawrag.processing.indexer --batch-size 8   # máy ít RAM
.venv/bin/python -m lawrag.processing.indexer --resume         # nạp tiếp sau khi dừng giữa chừng

.venv/bin/python -m lawrag.processing.loader                          # nạp vào POSTGRES_DSN
.venv/bin/python -m lawrag.processing.loader --today 2026-09-14       # mốc kiểm tra hiệu lực
.venv/bin/python -m lawrag.processing.loader --doc-ids 139264 175027  # chỉ thay dòng của vài văn bản
```

`load-db` cần PostgreSQL đang chạy và đã `make migrate`, không cần mô hình. Từ code thì gọi
`load_corpus(engine, RawStore(...), snapshot_date=...)`.

Embedding toàn kho trên CPU chậm (đo được ~30 chunk/phút với kho chưa lọc). Kho lớn thì chạy
`index` trên GPU thuê theo buổi (deviation #13), cách làm ở `docs/huong-dan-chay.md` mục 3.2.

`index` cần nhóm phụ thuộc `models` (`pip install -e ".[models]"`, kéo theo torch) và Qdrant
đang chạy ở `QDRANT_URL`. Lần đầu tải BGE-M3 (~2,2 GB) về cache Hugging Face.

## Đầu ra

| File | Nội dung |
|---|---|
| `data/processed/chunks.jsonl` | mỗi chunk một dòng, theo schema `lawrag.schemas.Chunk`, đã gắn hiệu lực cấp Điều; gồm cả chunk phụ lục |
| `data/processed/scope.jsonl` | mỗi văn bản trong raw một dòng: `keep`, `reason`, `depth` |
| `data/processed/parser_report.jsonl` | mỗi văn bản một dòng: số Điều, số Khoản, số phụ lục, số chunk, có dùng parser dự phòng không, có mâu thuẫn hiệu lực không, số chunk có hiệu lực riêng, danh sách cảnh báo |
| `data/processed/parser_issues.txt` | chỉ những văn bản có cảnh báo: `id, số hiệu, class|fallback, cảnh báo` |
| `data/processed/text_relations.jsonl` | quan hệ đọc từ câu chữ: văn bản nói, văn bản bị tác động, loại, Điều/Khoản, câu làm bằng chứng (`make process`) |
| `data/processed/validity_hints.jsonl` | văn bản có cảnh báo B, C (`make process`) |
| `data/processed/relations.jsonl` | cạnh quan hệ đã chuẩn hóa, nguồn của tool `get_related_documents` |
| `data/processed/external_documents.jsonl` | tên và số hiệu của văn bản ngoài kho ở đầu cạnh (`make knowledge`, chỉ khi chạy cả kho); 15.070 dòng trên snapshot 2026-10-01 |
| `data/processed/article_status.jsonl` | sự kiện hiệu lực cấp Điều, nguồn của node `filter_validity` |
| `data/processed/definitions.jsonl` | bảng thuật ngữ, nguồn của tool `lookup_definition` |
| `data/processed/validity_conflicts.txt` | văn bản có dữ liệu hiệu lực mâu thuẫn, chờ người duyệt |
| `docs/notes/corpus-stats.md` | bảng thống kê kho do `make corpus-stats` sinh, tất định, không sửa tay |
| collection Qdrant `QDRANT_COLLECTION` | mỗi chunk một point: vector `dense` + `sparse`, payload là Chunk làm phẳng (`make index`) |
| PostgreSQL `POSTGRES_DSN` | bảy bảng `documents`, `articles`, `clauses`, `doc_relations`, `external_documents`, `article_status`, `definitions` được thay toàn bộ; `snapshots` thêm hoặc cập nhật (`make load-db`) |

Lệnh ghi đè toàn bộ đầu ra mỗi lần chạy. Riêng `index` là upsert: chunk cùng `chunk_id` được
ghi đè, chunk đã bị bỏ khỏi `chunks.jsonl` **vẫn còn** trong collection cho tới khi chạy
`--recreate`. `load-db` thì ngược lại: xóa rồi chèn lại cả sáu bảng, nên văn bản bị loại khỏi
`data/raw/docs` biến mất khỏi PostgreSQL ngay lần chạy sau; ba bảng vận hành không bị đụng tới.
Với `--doc-ids` chỉ dòng của các văn bản đó bị thay (id không còn trong `data/raw` thì bị xóa),
`doc_relations` và `external_documents` giữ nguyên vì quan hệ không thuộc riêng văn bản nào; đổi `edges.jsonl` thì chạy
lại cả kho.
Dòng trùng khóa (số Điều hoặc số Khoản lặp trong một văn bản) bị bỏ và in ra cuối lệnh. Giá trị dài hơn cột VARCHAR làm lệnh dừng, không tự cắt.

## Test

```bash
.venv/bin/pytest tests/processing -q
```

Fixture ở `tests/processing/fixtures/`: `modern_law.html` (kiểu mới, có class `prov-*`) và
`legacy_doc.html` (kiểu cũ, dùng `div`, có đoạn trùng và số Điều nhảy cóc). Sau khi crawl dữ liệu
thật thì thay hai fixture này bằng HTML thật của 1 luật, 2 nghị định, 2 thông tư.

## Metadata LLM cho Điều thiếu tiêu đề

Các Điều `unit="article"` có số Điều, nội dung nhưng parser không tìm thấy tiêu đề có thể được
đề xuất `generated_title` và `generated_summary`. Kết quả nằm riêng ở
`data/processed/generated_article_metadata.jsonl`, kèm hash nguyên văn để không dùng cache lỗi
thời; lệnh không sửa `data/raw`. Bắt đầu bằng lô nhỏ để xem mẫu, sau đó bỏ `--limit` để chạy tiếp:

```bash
# Nếu đã có cache trên HF và máy này chưa có file cache local:
make metadata-pull

# Nếu chưa có cache local, chạy lô nhỏ để kiểm mẫu rồi chạy tiếp phần còn lại:
make generate-article-metadata ARGS="--limit 10"
# kiểm tra mẫu trước khi chạy tiếp
make generate-article-metadata
make metadata-push
make process
make index
make load-db
```

Mỗi kết quả được checkpoint ngay nên chạy lại sẽ tiếp tục phần còn thiếu. Cache không commit vào Git;
`make metadata-push` tải cache lên HF dataset, máy khác dùng `make metadata-pull` để nhận cache.
`metadata-pull` dừng nếu file local đã tồn tại để tránh ghi đè. `make process` ghép
metadata khớp hash vào chunk; cần chạy lại `make index` đầy đủ vì nội dung embedding đã thay đổi.
`make load-db` lưu metadata vào bảng articles. Tiêu đề/tóm tắt chỉ hỗ trợ tìm kiếm và hiển thị,
không phải nội dung luật hay căn cứ trích dẫn; hãy soát lô mẫu trước khi chạy cả corpus.
