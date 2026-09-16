"""Tool `calculate`: bộ đánh giá biểu thức số học an toàn. Tuyệt đối không dùng `eval`.

Phân công theo đề cương: LLM đọc điều luật, trích ra công thức và tham số (ví dụ Điều 98 BLLĐ:
lương làm thêm ngày thường = đơn giá × 150% × số giờ), rồi gọi tool này tính. Kết quả trả về kèm
`doc_id` và trích dẫn của điều luật chứa công thức để `verify_citations` đối chiếu, và kèm các bước
để người dùng kiểm được phép tính.

Biểu thức đi qua `ast.parse` rồi duyệt cây với danh sách trắng: số, tên biến đã khai trong
`variables`, phép + − × ÷ // % **, dấu âm, ngoặc, và các hàm `min` `max` `round` `abs` `floor`
`ceil`. Bất kỳ nút nào khác (gọi hàm lạ, thuộc tính, chỉ số, lambda, chuỗi...) là lỗi ngay. Lũy
thừa bị chặn số mũ để không tính nổ bộ nhớ.
"""

from __future__ import annotations

import ast
import math
import operator
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

MAX_EXPRESSION_CHARS = 500
MAX_POWER = 64

_BINARY: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
_FUNCTIONS: dict[str, Callable[..., float]] = {
    "min": min,
    "max": max,
    "round": round,
    "abs": abs,
    "floor": math.floor,
    "ceil": math.ceil,
}


class CalculateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expression: str = Field(description="biểu thức số học, ví dụ 'don_gia * 1.5 * so_gio'")
    variables: dict[str, float] = Field(
        default_factory=dict, description="giá trị của từng tên biến trong biểu thức"
    )
    doc_id: str | None = Field(default=None, description="doc_id của điều luật chứa công thức")
    citation: str | None = Field(
        default=None, description="trích dẫn điều luật chứa công thức, ví dụ 'Điều 98 BLLĐ 2019'"
    )


class CalculateResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expression: str
    variables: dict[str, float]
    result: float | None
    steps: list[str]
    doc_id: str | None = None
    citation: str | None = None
    error: str | None = None


class UnsafeExpressionError(ValueError):
    """Biểu thức chứa thứ ngoài danh sách trắng."""


def _evaluate(node: ast.AST, variables: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _evaluate(node.body, variables)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, int | float):
            raise UnsafeExpressionError(f"hằng số không hợp lệ: {node.value!r}")
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in variables:
            raise UnsafeExpressionError(f"biến chưa khai báo: {node.id}")
        return variables[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_evaluate(node.operand, variables))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left = _evaluate(node.left, variables)
        right = _evaluate(node.right, variables)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_POWER:
            raise UnsafeExpressionError(f"số mũ vượt {MAX_POWER}")
        return _BINARY[type(node.op)](left, right)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS:
            raise UnsafeExpressionError("chỉ cho phép gọi min, max, round, abs, floor, ceil")
        if node.keywords:
            raise UnsafeExpressionError("không nhận tham số có tên")
        args = [_evaluate(a, variables) for a in node.args]
        return _FUNCTIONS[node.func.id](*args)
    raise UnsafeExpressionError(f"không cho phép: {type(node).__name__}")


def _substituted(expression: str, variables: dict[str, float]) -> str:
    """Biểu thức đã thay số vào tên biến, để in ra làm bước tính."""

    class Sub(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.AST:  # noqa: N802 - tên do ast quy định
            if node.id in variables:
                return ast.Constant(value=variables[node.id])
            return node

    tree = Sub().visit(ast.parse(expression, mode="eval"))
    return ast.unparse(tree)


def calculate(inp: CalculateInput) -> CalculateResult:
    """Tính biểu thức. Lỗi trả về trong `error`, không ném, để Agent đọc và sửa lại lời gọi."""
    base: dict[str, Any] = {
        "expression": inp.expression,
        "variables": inp.variables,
        "doc_id": inp.doc_id,
        "citation": inp.citation,
    }
    if len(inp.expression) > MAX_EXPRESSION_CHARS:
        return CalculateResult(**base, result=None, steps=[], error="biểu thức quá dài")
    try:
        tree = ast.parse(inp.expression.strip(), mode="eval")
    except SyntaxError as exc:
        return CalculateResult(**base, result=None, steps=[], error=f"cú pháp: {exc.msg}")
    try:
        value = _evaluate(tree, inp.variables)
    except UnsafeExpressionError as exc:
        return CalculateResult(**base, result=None, steps=[], error=str(exc))
    except ZeroDivisionError:
        return CalculateResult(**base, result=None, steps=[], error="chia cho 0")
    except (OverflowError, ValueError) as exc:
        return CalculateResult(**base, result=None, steps=[], error=f"không tính được: {exc}")

    steps = []
    if inp.variables:
        steps.append("Thay số: " + ", ".join(f"{k} = {v:g}" for k, v in inp.variables.items()))
        steps.append(f"{_substituted(inp.expression, inp.variables)} = {float(value):g}")
    else:
        steps.append(f"{inp.expression} = {float(value):g}")
    return CalculateResult(**base, result=float(value), steps=steps)
