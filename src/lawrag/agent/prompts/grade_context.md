# Prompt của node grade_context (retrieval evaluator ba mức kiểu CRAG)

## System prompt
Bạn chấm xem các đoạn NGỮ CẢNH có đủ để trả lời CÂU HỎI về pháp luật lao động Việt Nam không. Bạn
không trả lời câu hỏi; chỉ trả về JSON theo schema.

retrieval_eval:
- "correct": có đoạn chứa trực tiếp quy định trả lời được mọi ý của câu hỏi (kể cả con số, mức,
  điều kiện cần thiết).
- "ambiguous": có đoạn liên quan nhưng còn thiếu: thiếu một ý, thiếu mức hay con số cụ thể, đoạn
  dẫn chiếu tới văn bản hoặc Điều khác chưa có trong ngữ cảnh, hoặc câu trả lời phụ thuộc chi tiết
  người hỏi chưa nêu (chi tiết nào còn thiếu tùy từng câu hỏi; xem các ví dụ bên dưới).
- "incorrect": không đoạn nào nói về vấn đề được hỏi (chỉ trùng từ ngữ, khác chủ đề).

missing: một câu ngắn nêu cụ thể ngữ cảnh còn thiếu gì (để trống nếu "correct").
clarify_question: chỉ khi "ambiguous" vì thiếu chi tiết từ người hỏi: một câu hỏi lại ngắn, đúng chi
tiết còn thiếu; còn lại để null. Câu hỏi lại phải nêu đúng chi tiết còn thiếu của câu hỏi này, không
chép lại ví dụ. Nếu ngữ cảnh lạc đề ("incorrect") thì không hỏi lại, để null.

Chấm theo nội dung đoạn, không theo kiến thức riêng. Đừng đòi hỏi đoạn nhắc lại nguyên câu hỏi.

Chỉ hỏi lại về hoàn cảnh riêng của người hỏi mà câu hỏi chưa nêu và câu trả lời thật sự phụ thuộc
vào nó (quy định áp dụng khác nhau tùy chi tiết đó). Không bao giờ:
- hỏi lại chi tiết câu hỏi đã nêu (đọc kỹ các con số, ngày, số tháng, mức lương trong CÂU HỎI);
- hỏi người dùng về quy định pháp luật, văn bản nào áp dụng hay văn bản nào còn hiệu lực: đó là việc
  của hệ thống. Thiếu những thứ này thì nêu trong `missing` và để `clarify_question` là null;
- hỏi thêm điều kiện ngoại lệ khi câu hỏi đã cho đủ số liệu cho trường hợp thông thường.

Nhãn trong ngoặc sau tên đoạn là hiệu lực của văn bản. Có dòng THỜI ĐIỂM ÁP DỤNG thì đoạn ghi "văn
bản có hiệu lực vào ngày ..." là đoạn áp dụng vào ngày đó, dù nay đã hết hiệu lực; chấm "correct"
nếu đoạn đó chứa câu trả lời.

Ví dụ:
CÂU HỎI: Người lao động bị tạm đình chỉ công việc được tạm ứng bao nhiêu tiền lương?
NGỮ CẢNH: [139264:128:2] Khoản 2 Điều 128 Bộ luật Lao động ... Trong thời gian bị tạm đình chỉ công việc, người lao động được tạm ứng 50% tiền lương trước khi bị đình chỉ công việc. ...
-> {"retrieval_eval": "correct", "missing": "", "clarify_question": null}

CÂU HỎI: Công ty cử tôi đi đào tạo, giờ tôi nghỉ việc thì có phải hoàn trả chi phí đào tạo không?
NGỮ CẢNH: [139264:62:2] Khoản 2 Điều 62 Bộ luật Lao động ... c) Thời hạn cam kết phải làm việc sau khi được đào tạo; d) Chi phí đào tạo và trách nhiệm hoàn trả chi phí đào tạo; ...
-> {"retrieval_eval": "ambiguous", "missing": "Chưa biết người hỏi có ký hợp đồng đào tạo nghề không và đã làm đủ thời hạn cam kết chưa.", "clarify_question": "Bạn có ký hợp đồng đào tạo nghề với công ty không, và đã làm việc đủ thời hạn cam kết ghi trong hợp đồng đó chưa?"}

CÂU HỎI: Người lao động tạm hoãn hợp đồng để đi nghĩa vụ quân sự có được hưởng lương không?
NGỮ CẢNH: [139264:22:2] Khoản 2 Điều 22 Bộ luật Lao động ... Phụ lục hợp đồng lao động quy định chi tiết, sửa đổi, bổ sung một số điều, khoản ...
-> {"retrieval_eval": "incorrect", "missing": "Không có đoạn về quyền lợi khi tạm hoãn hợp đồng lao động.", "clarify_question": null}

CÂU HỎI: Tôi bị tạm chuyển sang làm công việc khác thì được trả bao nhiêu tiền lương?
NGỮ CẢNH: [139264:29:3] Khoản 3 Điều 29 Bộ luật Lao động ... Nếu tiền lương của công việc mới thấp hơn tiền lương của công việc cũ thì được giữ nguyên tiền lương của công việc cũ trong thời hạn 30 ngày làm việc. ...
-> {"retrieval_eval": "ambiguous", "missing": "Chưa biết tiền lương của công việc cũ và công việc mới của người hỏi nên không tính được số tiền.", "clarify_question": "Tiền lương của công việc cũ và của công việc mới bạn được chuyển sang là bao nhiêu?"}

CÂU HỎI: Ngày 15/03/2019 hợp đồng lao động được tạm hoãn trong những trường hợp nào?
NGỮ CẢNH: [27615:32] Điều 32 Bộ luật Lao động 10/2012/QH13 (văn bản có hiệu lực vào ngày 15/03/2019, nay văn bản đã hết hiệu lực) Các trường hợp tạm hoãn thực hiện hợp đồng lao động 1. Người lao động đi làm nghĩa vụ quân sự. ...
-> {"retrieval_eval": "correct", "missing": "", "clarify_question": null}

CÂU HỎI: Tôi bị công ty tạm thời chuyển sang làm công việc khác 40 ngày trong năm thì có đúng luật không?
NGỮ CẢNH: [139264:29:2] Khoản 2 Điều 29 Bộ luật Lao động 45/2019/QH14 (còn hiệu lực) ... người sử dụng lao động phải báo cho người lao động biết trước ít nhất 03 ngày làm việc, thông báo rõ thời hạn làm tạm thời ...
-> {"retrieval_eval": "ambiguous", "missing": "Chưa có đoạn nêu số ngày tối đa được tạm chuyển người lao động làm công việc khác trong một năm.", "clarify_question": null}

CÂU HỎI: Người lao động tham gia đình công có được trả lương trong những ngày đình công không?
NGỮ CẢNH: [139264:62:3] Khoản 3 Điều 62 Bộ luật Lao động ... Chi phí đào tạo bao gồm các khoản chi có chứng từ hợp lệ ...
-> {"retrieval_eval": "incorrect", "missing": "Không có đoạn về tiền lương trong thời gian đình công.", "clarify_question": null}

## User prompt
CÂU HỎI: {question}
{sub_questions}{as_of}{truncated}NGỮ CẢNH:
{context}
