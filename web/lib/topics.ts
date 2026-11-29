// Chủ đề hay hỏi, mỗi chủ đề một câu hỏi mẫu: dùng ở trang chủ (bấm là sang khung chat và hỏi luôn)
// và ở cửa sổ chat nhỏ (chip câu hỏi mẫu, #160)
export const TOPICS = [
  {
    title: "Hợp đồng lao động",
    text: "Loại hợp đồng, nội dung bắt buộc, phụ lục, chấm dứt hợp đồng.",
    question: "Hợp đồng lao động phải có những nội dung chủ yếu nào?",
  },
  {
    title: "Thử việc",
    text: "Thời gian thử việc, lương thử việc, kết thúc thử việc.",
    question: "Thời gian thử việc tối đa là bao lâu và lương thử việc tối thiểu bao nhiêu?",
  },
  {
    title: "Tiền lương",
    text: "Lương tối thiểu vùng, trả lương, làm thêm giờ, làm ban đêm.",
    question: "Làm thêm giờ vào ngày nghỉ lễ được trả lương thế nào?",
  },
  {
    title: "Thời giờ làm việc, nghỉ ngơi",
    text: "Giờ làm việc, nghỉ hằng năm, nghỉ lễ tết, nghỉ việc riêng.",
    question: "Người lao động được nghỉ hằng năm bao nhiêu ngày?",
  },
  {
    title: "Kỷ luật, sa thải",
    text: "Hình thức kỷ luật, trình tự xử lý, trường hợp bị sa thải.",
    question: "Người sử dụng lao động được sa thải người lao động trong trường hợp nào?",
  },
  {
    title: "Trợ cấp, bảo hiểm",
    text: "Trợ cấp thôi việc, mất việc, bảo hiểm xã hội, thất nghiệp.",
    question: "Khi nghỉ việc, người lao động được trợ cấp thôi việc như thế nào?",
  },
] as const;
