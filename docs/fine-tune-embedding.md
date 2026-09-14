# Fine-tune mô hình embedding

**Đây là bước tùy chọn.** Đề cương mục 3.2 ghi rõ: chỉ thực hiện nếu Recall@k của mô hình có sẵn
chưa đạt mục tiêu, cụ thể là **Recall@5 dưới 0,85** trên bộ kiểm thử. Đọc mục 1 trước khi làm bất
cứ việc gì trong tài liệu này.

Công thức bên dưới lấy từ bài *Improving Vietnamese Legal Document Retrieval using Synthetic Data*
(arXiv:2412.00657), tóm tắt trong `docs/notes/related-work-data.md`. Trên bộ dữ liệu của họ, cách
này nâng Recall@10 từ 74,37% lên 89,29% và MRR@10 từ 48,93% lên 74,61%.

---

## 1. Khi nào nên làm, khi nào không

Chạy `make reindex` rồi đo trước đã:

```bash
.venv/bin/python -m lawrag.eval.retrieval_eval --split dev
```

| Kết quả Recall@5 trên dev | Nên làm gì |
|---|---|
| Từ 0,85 trở lên | **Không fine-tune.** Ghi kết quả vào báo cáo, dồn thời gian cho Agent. |
| Từ 0,75 đến 0,85 | Thử chỉnh trước: top_k, trọng số RRF, ngưỡng rerank, khai triển từ viết tắt. Rẻ hơn nhiều. |
| Dưới 0,75 | Xem lại chunking và metadata trước. Fine-tune không cứu được lỗi chunk. |
| Dưới 0,75 mà chunking đã đúng | Mới đến lượt fine-tune. |

Ba lý do nên cân nhắc kỹ: tốn 8 đến 15 giờ GPU thuê, sinh ra một mô hình phải tự lưu trữ và
version, và làm phần so sánh trong báo cáo phức tạp hơn vì phải nói rõ baseline nào dùng mô hình
gốc, cấu hình nào dùng mô hình đã fine-tune.

---

## 2. Sinh dữ liệu huấn luyện

### 2.1. Nguyên tắc

Dữ liệu huấn luyện là các cặp (câu hỏi, điều luật đúng). Không có sẵn nên phải sinh bằng LLM, dùng
chính endpoint Qwen3-14B đang cấu hình trong `.env`.

**Tuyệt đối không dùng bộ kiểm thử để huấn luyện.** Bộ 150 đến 200 câu gán nhãn tay chỉ dùng để
đánh giá. Dữ liệu huấn luyện sinh từ những Điều còn lại trong kho.

### 2.2. Cách nhắc quyết định chất lượng

Đây là phát hiện quan trọng nhất của bài báo. Nhắc thẳng "sinh câu hỏi cho đoạn này" cho tỷ lệ
đoạn đúng nằm trong top 10 chỉ 8,26%. Nhắc theo khía cạnh cho 82,06%.

Mẫu nhắc:

```
Dưới đây là một điều luật. Hãy xác định 1 đến 5 khía cạnh khác nhau mà điều luật này quy định.
Với mỗi khía cạnh, viết một câu hỏi tự nhiên bằng tiếng Việt mà người lao động hoặc người sử dụng
lao động có thể hỏi, và câu hỏi đó phải được trả lời trọn vẹn bởi chính điều luật này.

Yêu cầu:
- Câu hỏi phải đứng độc lập, người đọc không nhìn thấy điều luật vẫn hiểu.
- Không dùng các cụm tham chiếu nội bộ như "quy định này", "điều này", "khoản trên".
- Không nhắc số hiệu văn bản hay số Điều trong câu hỏi.
- Trả về JSON: {"questions": ["...", "..."]}

Điều luật:
{context_string}
{text}
```

### 2.3. Hai bước lọc bắt buộc

1. **Lọc tham chiếu nội bộ.** Bỏ câu chứa "quy định này", "điều này", "khoản này", "nêu trên",
   "như sau". Những câu đó chỉ có nghĩa khi đã nhìn thấy điều luật, nên vô dụng khi truy xuất.
2. **Lọc bằng chính bộ truy xuất.** Đem từng câu hỏi truy xuất trên kho bằng BGE-M3 gốc. Nếu Điều
   nguồn của nó **không** nằm trong top 40 thì bỏ câu đó. Câu hỏi mà chính mô hình gốc không tìm
   nổi đoạn nguồn thường là câu sai đề hoặc quá mơ hồ.

Quy mô hợp lý cho kho lao động: mỗi Điều 2 đến 3 câu, kho khoảng vài nghìn Điều, sau lọc còn
khoảng 5 đến 10 nghìn cặp. Không cần tới hàng trăm nghìn như bài báo.

### 2.4. Khai thác hard negative

Negative ngẫu nhiên gần như vô dụng vì mô hình phân biệt được ngay. Phải lấy **đoạn khó**: những
Điều mà mô hình gốc xếp hạng cao cho câu hỏi đó nhưng không phải đáp án.

Cách làm: với mỗi câu hỏi, truy xuất top 50 bằng BGE-M3 gốc, bỏ Điều đúng ra, rồi lấy 7 đoạn từ
vị trí khoảng 10 đến 40. Bỏ qua vài vị trí đầu vì chúng hay là đoạn đúng ở dạng khác, ví dụ Điều
của văn bản hướng dẫn nói cùng nội dung, gán làm negative sẽ dạy sai cho mô hình.

Định dạng mỗi dòng trong `data/processed/train_pairs.jsonl`:

```json
{"query": "...", "pos": ["nguyên văn Điều đúng"], "neg": ["đoạn khó 1", "... 7 đoạn"]}
```

---

## 3. Huấn luyện

### 3.1. Chọn phạm vi

BGE-M3 sinh ba loại biểu diễn: dense, sparse và ColBERT. Huấn luyện cả ba cùng lúc cần thư viện
`FlagEmbedding` và nhiều VRAM hơn.

Với đồ án, **chỉ fine-tune phần dense** là đủ và đơn giản hơn nhiều: dùng `sentence-transformers`,
giữ nguyên phần sparse của mô hình gốc. Hybrid search vẫn hoạt động vì hai nhánh độc lập nhau.

### 3.2. Cấu hình tham khảo

| Tham số | Giá trị | Ghi chú |
|---|---|---|
| Mô hình gốc | `BAAI/bge-m3` | Giữ nguyên tokenizer |
| Hàm mất mát | `MultipleNegativesRankingLoss` | Chuẩn cho dữ liệu dạng (query, pos, negs) |
| Batch size | 2 đến 4 | Trên card 24GB, kèm gradient accumulation 8 đến 16 |
| Max sequence length | 512 | Điều luật sau chunking hiếm khi dài hơn |
| Learning rate | 1e-5 đến 2e-5 | Cao hơn dễ làm hỏng biểu diễn đa ngữ |
| Epoch | 1 đến 2 | Dữ liệu tổng hợp, huấn luyện lâu là học thuộc nhiễu |
| Warmup | 10% số bước | |
| Precision | bf16 | |
| Gradient checkpointing | bật | Đổi tốc độ lấy VRAM, gần như bắt buộc trên 24GB |

Ước lượng: 5 đến 10 nghìn cặp, 2 epoch, card 4090 24GB, khoảng 2 đến 4 giờ. Cộng thời gian sinh
dữ liệu và đo lại, tổng khoảng 8 đến 15 giờ GPU, tức 5 đến 10 USD theo giá community cloud.

### 3.3. Khung script

Đặt ở `src/lawrag/processing/finetune.py`, chạy trên GPU box, không phải máy cá nhân:

```python
from sentence_transformers import SentenceTransformer, SentenceTransformerTrainer
from sentence_transformers.losses import MultipleNegativesRankingLoss
from sentence_transformers.training_args import SentenceTransformerTrainingArguments
```

Ba điểm dễ sai:

- Dataset phải có cột theo thứ tự `anchor`, `positive`, rồi các cột negative. `MultipleNegativesRankingLoss`
  đọc theo vị trí cột, đặt sai thứ tự thì nó coi negative là positive mà không báo lỗi.
- Đặt `model.max_seq_length = 512` **trước** khi huấn luyện, mặc định của BGE-M3 là 8192 và sẽ ăn
  hết VRAM.
- Lưu mô hình vào thư mục riêng có ghi ngày, ví dụ `models/bge-m3-labor-2026-10-01`, đừng ghi đè
  mô hình gốc trong cache.

---

## 4. Đánh giá và quyết định giữ hay bỏ

Đo **trên tập dev**, cùng một bộ câu hỏi, chỉ đổi mô hình embedding:

```bash
# mô hình gốc
EMBEDDING_MODEL=BAAI/bge-m3 make reindex
.venv/bin/python -m lawrag.eval.retrieval_eval --split dev

# mô hình đã fine-tune
EMBEDDING_MODEL=./models/bge-m3-labor-2026-10-01 make reindex
.venv/bin/python -m lawrag.eval.retrieval_eval --split dev
```

Bảng phải điền vào báo cáo:

| Cấu hình | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|
| BGE-M3 gốc | | | | |
| BGE-M3 fine-tune | | | | |

Giữ mô hình mới **chỉ khi** Recall@5 tăng ít nhất 3 điểm phần trăm và không cấu hình nào tụt.
Tăng dưới mức đó thì nằm trong nhiễu của bộ kiểm thử cỡ nhỏ, không đáng đánh đổi sự phức tạp.

Ba điều phải ghi rõ trong báo cáo nếu dùng mô hình fine-tune:

1. Dữ liệu huấn luyện là tổng hợp, sinh bằng LLM, không phải dữ liệu gán nhãn tay.
2. Bộ kiểm thử hoàn toàn tách khỏi dữ liệu huấn luyện.
3. Con số cuối cùng đo trên tập test, chạy một lần, không phải trên tập dev đã dùng để chỉnh.

---

## 5. Sau khi giữ mô hình mới

- Đặt `EMBEDDING_MODEL` trong `.env` trỏ vào thư mục mô hình.
- Chạy lại `make reindex`. Vector cũ không dùng chung được với mô hình mới, phải đánh chỉ mục lại
  toàn bộ.
- Đưa mô hình lên Hugging Face Hub ở chế độ riêng tư, hoặc lưu vào network volume của GPU box.
  Thư mục mô hình khoảng 2,2 GB, **không commit vào git**.
- Ghi một dòng vào `docs/notes/deviations.md` nếu quyết định này làm đề cương mục 3.2 không còn
  đúng, vì ở đó fine-tune đang được mô tả là bước tùy chọn.

---

## 6. Việc trong TODO tương ứng

Giai đoạn 3: *(tùy chọn, GPU) Fine-tune BGE-M3, chỉ làm nếu Recall@5 < 0,85*. Nếu quyết định làm
thì tách thành bốn việc con: sinh dữ liệu, khai thác hard negative, huấn luyện, đo và quyết định.
