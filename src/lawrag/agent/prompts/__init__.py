"""Prompt của các node, để ngoài code node. Ví dụ few-shot lấy từ tình huống lao động.

Mỗi module một node: `intake` (contextualize + route + plan), `react` (vòng chọn tool), `grade`
(chấm ngữ cảnh), `rewrite` (viết lại truy vấn), `generate` (sinh câu trả lời có trích dẫn),
`critique` (tự phê bình). Prompt là hằng chuỗi và hàm dựng messages; không gọi LLM ở đây.
"""
