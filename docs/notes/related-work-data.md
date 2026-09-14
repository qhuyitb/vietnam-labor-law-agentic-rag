# Khảo sát: các dự án cùng đề tài làm thêm gì ở khâu dữ liệu

Ngày khảo sát: 2026-09-14. Mục đích: so phần dữ liệu của đề tài với các dự án và bài báo cùng
làm RAG pháp luật Việt Nam, xem họ có bước nào mình chưa có.

Kết luận ngắn: **kiến trúc dữ liệu của mình đang ở mức tốt** so với mặt bằng (dùng API chính
thống, cấu trúc điều khoản từ nguồn, quan hệ văn bản có mã, hiệu lực hai cấp). Có **năm bước**
các nhóm khác làm mà mình chưa có, trong đó ba bước rẻ và đáng làm.

---

## 1. Những gì mình đã có mà phần lớn dự án khác không có

| Mình có | Phần lớn dự án khác |
|---|---|
| Lấy qua API gateway chính thống của Bộ Tư pháp | Cào HTML từ thuvienphapluat.vn hoặc luatvietnam.vn (nguồn thứ cấp, không trích dẫn được) |
| Cấu trúc Điều/Khoản đọc từ class `prov-*` do nguồn gắn | Regex tự đoán, hoặc cắt theo độ dài token |
| Quan hệ văn bản theo 13 mã đã kiểm chứng, hai chiều | Không có, hoặc chỉ có liên kết dạng chữ |
| Hiệu lực hai cấp (văn bản và Điều), có cờ mâu thuẫn | Chỉ lọc "còn hiệu lực" ở cấp văn bản |
| Snapshot có ngày, raw JSON giữ nguyên | Không ghi thời điểm chụp |

Đáng chú ý: [PenalLawChatbot](https://github.com/trunghieu1206/PenalLawChatbot) quảng cáo có
"temporal validity filtering" nhưng README không nói lấy dữ liệu sửa đổi ở đâu và lọc thế nào.
Tức đây vẫn là chỗ trống trong các dự án Việt Nam, và là chỗ đề tài mình nhận là đóng góp riêng.

---

## 2. Năm bước họ có mà mình chưa có

### 2.1. Bổ sung metadata bằng LLM cho Điều thiếu tiêu đề — **đáng làm**

Nhóm FPT IS tại VLSP 2025 DRiLL
([paper](https://aclanthology.org/2025.vlsp-1.18.pdf)) gặp đúng vấn đề mình đã gặp: nhiều Điều
trong kho **không có tiêu đề**, làm mất ngữ cảnh khi embedding. Họ dùng Qwen2.5-7B-Instruct sinh
tiêu đề và tóm tắt cho những Điều đó, gắn vào metadata.

Kết quả ablation trên bảng xếp hạng công khai, rất mạnh:

| Độ đo | Có bổ sung metadata + hierarchical chunking | Không có |
|---|---|---|
| Precision | 0,7981 | 0,4341 |
| Recall | 0,7981 | 0,4992 |
| F2-Macro | 0,7426 | 0,4847 |

Chính họ ghi trong mục Limitations rằng rủi ro là LLM bịa tiêu đề. Cách dùng an toàn cho đề tài
mình: **chỉ sinh cho những Điều mà parser đã gắn cảnh báo "không có số hoặc không có tiêu đề"**,
lưu vào một trường riêng đánh dấu rõ là do máy sinh, dùng cho embedding và hiển thị gợi ý, **tuyệt
đối không dùng làm nội dung trích dẫn**. Cách này vừa lấy được lợi ích vừa không phá nguyên tắc
"không đoán" của parser.

### 2.2. Sinh câu hỏi tổng hợp theo khía cạnh để dựng bộ kiểm thử — **đáng làm**

Bài [Improving Vietnamese Legal Document Retrieval using Synthetic Data](https://arxiv.org/html/2412.00657v1)
sinh hơn 620 nghìn câu hỏi từ 140 nghìn đoạn luật bằng Llama 3 70B. Phát hiện quan trọng là
**cách nhắc quyết định chất lượng**:

| Cách nhắc | Tỷ lệ đoạn đúng nằm trong top 10 |
|---|---|
| Nhắc thẳng "sinh câu hỏi cho đoạn này" | 8,26% |
| Nhắc theo khía cạnh: "tìm 1–5 khía cạnh trong đoạn, mỗi khía cạnh một câu hỏi" | 82,06% |

Hai bước lọc của họ cũng nên bắt chước: bỏ câu hỏi có tham chiếu nội bộ kiểu "quy định này", và
bỏ câu hỏi mà chính đoạn nguồn không nằm trong top 40 khi truy xuất lại bằng BGE-M3.

Với đề tài mình, việc này **không thay thế** bộ kiểm thử gán nhãn tay mà đề cương yêu cầu. Nó
dùng để sinh bản nháp cho nhóm 1 và nhóm 2, rút ngắn thời gian viết 150–200 câu; người vẫn phải
duyệt và sửa. Nhóm 3 (hiệu lực), nhóm 4 (từ chối) và nhóm 5 (tính toán) phải viết tay vì LLM
không sinh được.

### 2.3. Khai triển từ viết tắt và từ đồng nghĩa — **đáng làm, rẻ nhất**

[vn-legal-rag](https://github.com/hienlh/vn-legal-rag) có bước mở rộng viết tắt và khai thác từ
đồng nghĩa trong khâu xử lý offline. Với lĩnh vực lao động, người dùng gõ tắt rất nhiều: BHXH,
BHYT, BHTN, NLĐ, NSDLĐ, HĐLĐ, ATVSLĐ, TƯLĐTT. Tìm ngữ nghĩa có thể trượt, mà BM25 thì chắc chắn
trượt nếu văn bản viết đầy đủ còn câu hỏi viết tắt.

Làm một bảng tra tĩnh khoảng 30 mục trong `processing/`, áp dụng khi chuẩn hóa truy vấn. Rẻ, không
rủi ro, và đo được bằng ablation riêng.

### 2.4. Đối chiếu chéo nhiều nguồn để kiểm chất lượng — **làm ở mức mẫu**

[UTS_VLC](https://huggingface.co/datasets/undertheseanlp/UTS_VLC) lấy toàn văn từ vbpl.vn rồi đối
chiếu chéo với congbao.chinhphu.vn, vanban.chinhphu.vn, vietlaw.quochoi.vn, thuvienphapluat.vn và
luatvietnam.vn. Họ phát hiện lỗi thật trong chính bản phát hành đầu của mình: 80 số hiệu trùng và
37 bản ghi sai, phải dựng lại, từ 318 xuống 306 văn bản.

Đề tài mình không cần đối chiếu toàn kho. Nhưng nên **đối chiếu tay 5 văn bản mẫu** với Công báo
để xác nhận toàn văn khớp, và viết kết quả vào báo cáo như một bước kiểm chất lượng dữ liệu. Đây
cũng là cách trả lời nếu hội đồng hỏi "làm sao biết dữ liệu đúng".

### 2.5. Khai thác hard negative khi fine-tune embedding — **chỉ khi cần**

Vẫn bài arXiv 2412.00657: hard negative khai thác bằng chính BGE-M3, mỗi câu hỏi ghép 1 đoạn đúng
và 7 đoạn khó (bi-encoder). Kết quả trên bộ của họ: Recall@10 từ 74,37% lên 89,29%, MRR@10 từ
48,93% lên 74,61%.

Đề cương mục 3.2 đã ghi fine-tune embedding là bước tùy chọn, chỉ làm nếu Recall@5 chưa đạt 0,85.
Nếu phải làm thì đi theo đúng công thức này thay vì tự nghĩ.

---

## 3. Những thứ họ làm mà mình **không nên** làm theo

| Họ làm | Vì sao mình không theo |
|---|---|
| Dựng knowledge graph bằng LLM trích thực thể và quan hệ ([vn-legal-rag](https://github.com/hienlh/vn-legal-rag): 1.299 thực thể, 2.709 quan hệ; SBV-LawGraph) | Mình đã có đồ thị quan hệ **chính thức** từ nguồn với 13 mã đã kiểm chứng. Trích bằng LLM vừa tốn vừa kém tin cậy hơn. |
| Truy xuất ba tầng có tóm tắt Chương và Điều, duyệt cây bằng LLM | Đổi kiến trúc truy xuất so với đề cương mục 3.2 (hybrid + rerank). Ngoài phạm vi, ghi vào hướng phát triển. |
| Chunk chồng lấn 2048 token, chồng 1024 | Cần thiết khi Điều dài hơn 10 nghìn token như corpus của họ. Kho lao động của mình Điều ngắn hơn nhiều, đã tách xuống Khoản là đủ. |
| Lấy dữ liệu từ thuvienphapluat.vn | Nguồn thứ cấp, không phải văn bản gốc, không trích dẫn được trong đồ án pháp lý. |

---

## 4. Bộ dữ liệu công khai có thể dùng để đối chiếu

Không dùng thay cho việc tự thu thập, vì kho của mình cần snapshot có ngày và raw JSON của chính
mình. Nhưng dùng để **kiểm tra độ phủ**: nếu họ có văn bản lao động mà mình không có thì phải xem
lại bước discover.

| Bộ | Quy mô | Ghi chú |
|---|---|---|
| [anhquan12/vietnamese-legal-documents](https://huggingface.co/datasets/anhquan12/vietnamese-legal-documents) | 153.420 metadata, 178.665 nội dung, **897.890 cạnh quan hệ** | Từ vbpl.vn, có kèm crawler Scrapy. Schema metadata rộng hơn mình: thêm người ký, chức danh, ngành, lĩnh vực, phạm vi, ngày đăng công báo. |
| [tmquan/vbpl-vn](https://huggingface.co/datasets/tmquan/vbpl-vn) | 158.822 văn bản | CC-BY-4.0, có cả embedding sẵn. |
| [Monmoonluna/vbpl-vn-legal-corpus](https://huggingface.co/datasets/Monmoonluna/vbpl-vn-legal-corpus) | 42.000 văn bản, 447.000 chunk theo Điều/Khoản, 14 loại quan hệ | Gần với cách chunk của mình nhất. |
| [undertheseanlp/UTS_VLC](https://huggingface.co/datasets/undertheseanlp/UTS_VLC) | 306 luật và bộ luật cấp cao nhất | Đã đối chiếu chéo 6 nguồn, dùng để kiểm toàn văn Bộ luật Lao động. |

Sáu trường metadata mình chưa lấy mà nguồn có: người ký, chức danh người ký, ngành, lĩnh vực,
phạm vi áp dụng, ngày đăng công báo. Trong đó **lĩnh vực và phạm vi** có thể dùng làm bộ lọc, nên
cân nhắc lấy thêm ngay từ bước crawl vì không tốn request nào.

---

## 5. Đề xuất cho đề tài, chờ chốt

Sắp theo tỷ lệ lợi ích trên công sức:

1. Bảng khai triển từ viết tắt lao động (khoảng 30 mục). Nửa ngày, không rủi ro.
2. Lấy thêm 6 trường metadata ở bước crawl. Vài dòng code, không tốn request.
3. Đối chiếu tay 5 văn bản mẫu với Công báo, viết vào báo cáo.
4. Sinh câu hỏi nháp theo khía cạnh cho nhóm 1 và 2 của bộ kiểm thử, người duyệt lại.
5. Sinh tiêu đề bằng LLM cho Điều thiếu tiêu đề, lưu trường riêng có đánh dấu.
6. Hard negative khi fine-tune embedding, chỉ khi Recall@5 dưới 0,85.

Mục 1, 2, 3 nằm trong phạm vi đề cương, chỉ là chi tiết cài đặt. Mục 4 và 5 là **thêm bước so với
đề cương**, nếu làm thì phải ghi vào `deviations.md` và bổ sung một dòng vào mục 3.1 của đề cương.

## 6. Nguồn

- Le Ba Hoai và cộng sự (2025). *Data Augmentation and Hierarchical Chunking for Deep Retrieval in the Expansive Legal Landscape*. VLSP 2025 DRiLL. [aclanthology.org/2025.vlsp-1.18.pdf](https://aclanthology.org/2025.vlsp-1.18.pdf)
- *Improving Vietnamese Legal Document Retrieval using Synthetic Data* (2024). [arXiv:2412.00657](https://arxiv.org/html/2412.00657v1)
- *Vietnamese Legal Information Retrieval in Question-Answering System* (2024). [arXiv:2409.13699](https://arxiv.org/pdf/2409.13699)
- *VLegal-Bench: Cognitively Grounded Benchmark for Vietnamese Legal Reasoning of LLMs*. [arXiv:2512.14554](https://arxiv.org/html/2512.14554v1)
- [hienlh/vn-legal-rag](https://github.com/hienlh/vn-legal-rag), [trunghieu1206/PenalLawChatbot](https://github.com/trunghieu1206/PenalLawChatbot), [cmtri2005/graphrag-legal-thesis](https://github.com/cmtri2005/graphrag-legal-thesis)
