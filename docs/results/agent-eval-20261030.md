# Buổi đo 30/10/2026: thinking bật/tắt trên dev và lượt test đầu tiên

RTX 3090 (Vast.ai), vLLM 0.11.0, `Qwen/Qwen3-14B-AWQ`, reranker `bge-reranker-v2-m3` chạy bằng vLLM,
HITL tắt. Chạy bằng `python -m lawrag.agent.run_baseline` (không qua `make`), nên `config` trong
jsonl không ghi `index_id` và chưa có trường `thinking` (thêm ở #125).

## File và lượt chạy

| Lượt | File (`baseline/`) | Split | Thinking |
|---|---|---|---|
| L1 | `agent-dev-20261030-104032.jsonl` | dev 49 | tắt |
| L2 | `agent-dev-20261030-110236.jsonl` | dev 49 | tắt |
| L3 | `agent-dev-20261030-112154.jsonl` | dev 49 | bật |
| L4 | `agent-dev-20261030-115553.jsonl` | dev 49 | bật |
| L5a | `agent-dev-20261030-123409.jsonl` | dev 49 | tắt |
| L5b | `agent-test-20261030-125359.jsonl` | test 129 | tắt |

Thinking bật không cải thiện trúng nhãn trên dev, giảm số lần chạm trần tool nhưng thời gian gấp
đôi; giữ thinking tắt mặc định (số liệu ở mô tả PR #123).

## Đính chính (soát ngày 01/11, #125)

- **Index:** các lượt này chạy trên index cũ không có `eff_to_inferred` (trước v10): ghi chú hiệu
  lực ghi "90/2019/NĐ-CP đã bị thay thế nhưng không rõ ngày" trong khi v10 có ngày 01/07/2022.
  Hệ quả: `filter_validity` không loại được các nghị định lương tối thiểu cũ, gây 3 câu `clarify` sai
  ở test (q3-03, q3-07, q3-11). Các câu `clarify` còn lại là do `grade_context` hỏi lại sai chỗ, không
  do index. Từ #125, `run_baseline` dừng nếu index không có `eff_to_inferred`.
- **"truncated 44/129"** là chạm trần `max_tool_calls_per_run` (4 lượt một lần chạy), không phải
  trần 12 lượt cho cả câu hỏi; chạm trần 12 lượt chỉ 12/129.
- **Nhãn:** q3-24 và q3-17 đã sửa ở #124; chấm lại L5b theo nhãn mới bằng `make eval-citations` ở
  `docs/results/agent-eval-20261101.md` (cột "PR #123").
- Các lỗi nêu trong mô tả PR (hỏi lại sai chỗ, q4-06 từ chối trước khi tìm, trượt đoạn gold, gọi
  `get_related_documents` thừa) được phân tích và sửa ở #125 và #126.
