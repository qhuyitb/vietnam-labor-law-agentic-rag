"""LLM giả cho test node và tool: trả lần lượt câu trả lời viết sẵn, không gọi mạng.

Một phần tử trong `responses` có thể là:
- `str`: nội dung AIMessage, hoặc JSON để structured output parse;
- một đối tượng pydantic: trả thẳng khi node gọi `structured(...)`;
- `AIMessage`: dùng khi cần `tool_calls` cho vòng ReAct.

`with_structured_output` được ghi đè để không cần `response_format`, còn `bind_tools` trả về
chính nó vì tool call đã nằm trong AIMessage viết sẵn. `calls` ghi lại mọi messages đã nhận để
test kiểm prompt.
"""

from __future__ import annotations

from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel, Field, PrivateAttr


class FakeLLM(BaseChatModel):
    responses: list[Any] = Field(default_factory=list)
    calls: list[list[BaseMessage]] = Field(default_factory=list)
    _index: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _next(self) -> Any:
        if self._index >= len(self.responses):
            raise AssertionError("FakeLLM hết câu trả lời viết sẵn")
        item = self.responses[self._index]
        self._index += 1
        return item

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs):
        self.calls.append(list(messages))
        item = self._next()
        if isinstance(item, AIMessage):
            message = item
        elif isinstance(item, BaseModel):
            message = AIMessage(content=item.model_dump_json())
        else:
            message = AIMessage(content=str(item))
        if message.usage_metadata is None:
            # Token giả để test đếm được: 10 vào, 5 ra mỗi lượt
            # Bộ đếm token của LangChain chỉ ghi khi có cả usage_metadata lẫn model_name
            message = message.model_copy(
                update={
                    "usage_metadata": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
                    "response_metadata": {"model_name": "fake"},
                }
            )
        return ChatResult(generations=[ChatGeneration(message=message)])

    def bind_tools(self, tools, **kwargs):  # noqa: ANN001 - chữ ký của BaseChatModel
        return self

    def with_structured_output(self, schema, **kwargs):  # noqa: ANN001
        def run(messages: Any) -> Any:
            self.calls.append(list(messages) if isinstance(messages, list) else [messages])
            item = self._next()
            if isinstance(item, BaseModel):
                return item
            if isinstance(item, AIMessage):
                item = item.content
            return schema.model_validate_json(str(item))

        return RunnableLambda(run)
