"""Tool `calculate`: tính biểu thức số học bằng bộ đánh giá AST an toàn. Tuyệt đối không dùng `eval`.

Phân công theo đề cương: LLM đọc điều luật, trích công thức và tham số (Điều 98 BLLĐ: tiền lương làm
thêm giờ ngày thường ít nhất bằng đơn giá × 150% × số giờ), rồi gọi tool này tính. Tool không biết gì
về luật, chỉ tính đúng; kết quả mang `passage_id` và `doc_id` của đoạn điều luật chứa công thức để
`verify_citations` đối chiếu, kèm các bước để người dùng tự kiểm.

Biểu thức đi qua `ast.parse` rồi duyệt cây theo danh sách trắng:

    số, tên biến khai trong `variables`, + - * / **, dấu âm, ngoặc, min, max, round, floor

`floor` (làm tròn xuống) cho các quy định kiểu "cứ đủ 05 năm thì tăng thêm 01 ngày" (Điều 114 BLLĐ).

Nút nào khác (gọi hàm lạ, thuộc tính, chỉ số, so sánh, chuỗi, lambda...) là lỗi. Riêng
`evaluate_condition` (điều kiện của bảng trường hợp, `agent/calc_table.py`, deviation #72) nhận thêm
phép so sánh và `and`, `or`, `not`; tool vẫn từ chối so sánh. Ký hiệu `%` sau một
số hay một biến nghĩa là **phần trăm** (`150%` là 1,5), không phải chia lấy dư: công thức trong luật
viết theo phần trăm, còn chia lấy dư không có nghĩa trong tính lương, trợ cấp. Ký hiệu toán viết tay
`×`, `÷`, `−` được đổi sang `*`, `/`, `-`. Phần thập phân dùng dấu chấm (`1.5`); dấu phẩy trong số
("1,5") bị từ chối vì nhầm được với dấu phẩy ngăn tham số của `min`/`max`.

Số tính bằng `Decimal`, không phải float: 0,1 + 0,2 ra đúng 0,3, tiền đồng không lệch đơn vị. Số mũ
chặn ở `MAX_EXPONENT`, độ lớn kết quả chặn ở `MAX_MAGNITUDE`, để một lời gọi hỏng không treo tiến
trình.

Lỗi không ném ra mà trả trong `error`, để Agent đọc lý do và gọi lại với biểu thức đã sửa.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable, Mapping
from decimal import (
    ROUND_FLOOR,
    ROUND_HALF_UP,
    Decimal,
    DecimalException,
    InvalidOperation,
    localcontext,
)

from pydantic import BaseModel, ConfigDict, Field

from lawrag.tools.base import ToolContext

MAX_EXPRESSION_CHARS = 300
MAX_NODES = 100
MAX_EXPONENT = 10
MAX_MAGNITUDE = Decimal("1e15")  # nghìn tỷ đồng: dư cho mọi khoản lương, trợ cấp
MAX_ROUND_DIGITS = 6

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# `150%`, `ty_le%`, `(a + b)%`: phần trăm khi theo sau là hết chuỗi, dấu cách, toán tử hoặc ngoặc đóng
# `%` là phần trăm khi đứng trước hết chuỗi, toán tử, ngoặc đóng, dấu phẩy; trong điều kiện của bảng
# trường hợp còn đứng trước phép so sánh hay and/or/not (`ty_le >= 5% and ty_le <= 30%`)
_PERCENT_RE = re.compile(r"%(?=\s*($|[-+*/),<>=!]|(?:and|or|not)\b))")
_DECIMAL_COMMA_RE = re.compile(r"\d,\d{1,2}(?!\d)")
_SYMBOLS = str.maketrans({"×": "*", "÷": "/", "−": "-", "–": "-"})

_BINARY: dict[type[ast.operator], Callable[[Decimal, Decimal], Decimal]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a**b,
}
_FUNCTIONS = ("min", "max", "round", "floor")


class CalculateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expression: str = Field(
        description=(
            "Biểu thức số học theo công thức trong điều luật, dùng tên biến tiếng Anh không dấu, "
            "ví dụ 'tien_luong * ty_le%'. Cho phép + - * / **, ngoặc, %, min, max, round, floor."
        )
    )
    variables: dict[str, float] = Field(
        default_factory=dict,
        description="Giá trị của từng tên biến trong biểu thức, ví dụ {'tien_luong': 8600000, 'ty_le': 65}.",
    )
    passage_id: str = Field(
        description=(
            "passage_id của đoạn điều luật chứa công thức, chép nguyên từ kết quả search_legal hoặc "
            "get_document; không tự ghép mã."
        )
    )


class CalculateResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expression: str
    variables: dict[str, float]
    passage_id: str
    doc_id: str
    result: float | None = None
    # Kết quả dạng chữ, đúng từng chữ số (Decimal), để câu trả lời chép lại không làm tròn sai
    result_text: str | None = None
    steps: list[str] = Field(default_factory=list)
    error: str | None = None


class UnsafeExpressionError(ValueError):
    """Biểu thức chứa thứ ngoài danh sách trắng hoặc vượt giới hạn."""


def normalize_expression(expression: str) -> str:
    """Đổi ký hiệu viết tay và phần trăm về cú pháp Python trước khi parse."""
    text = expression.strip().translate(_SYMBOLS)
    if _DECIMAL_COMMA_RE.search(text):
        raise UnsafeExpressionError("số thập phân dùng dấu chấm, ví dụ 1.5 thay vì 1,5")
    return _PERCENT_RE.sub("/100", text)


def _number(value: float | int | Decimal) -> Decimal:
    if isinstance(value, bool):
        raise UnsafeExpressionError("giá trị logic không phải là số")
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _check(value: Decimal) -> Decimal:
    if not value.is_finite() or abs(value) > MAX_MAGNITUDE:
        raise UnsafeExpressionError(f"kết quả vượt giới hạn {MAX_MAGNITUDE:,.0f}")
    return value


def _round(args: list[Decimal]) -> Decimal:
    if len(args) not in (1, 2):
        raise UnsafeExpressionError("round nhận 1 hoặc 2 tham số")
    digits = args[1] if len(args) == 2 else Decimal(0)
    if digits != digits.to_integral_value() or abs(digits) > MAX_ROUND_DIGITS:
        raise UnsafeExpressionError(
            f"số chữ số làm tròn phải là số nguyên từ -{MAX_ROUND_DIGITS} đến {MAX_ROUND_DIGITS}"
        )
    exponent = Decimal(1).scaleb(-int(digits))
    # làm tròn nửa lên như cách tính tiền thông thường, không làm tròn kiểu ngân hàng của Python
    return args[0].quantize(exponent, rounding=ROUND_HALF_UP)


def _evaluate(node: ast.AST, variables: dict[str, Decimal]) -> Decimal:
    if isinstance(node, ast.Expression):
        return _evaluate(node.body, variables)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, int | float):
            raise UnsafeExpressionError(f"hằng số không hợp lệ: {node.value!r}")
        return _number(node.value)
    if isinstance(node, ast.Name):
        if node.id not in variables:
            raise UnsafeExpressionError(f"biến chưa có giá trị trong variables: {node.id}")
        return variables[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
        value = _evaluate(node.operand, variables)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left = _evaluate(node.left, variables)
        right = _evaluate(node.right, variables)
        if isinstance(node.op, ast.Pow) and (
            abs(right) > MAX_EXPONENT or right != right.to_integral_value()
        ):
            raise UnsafeExpressionError(f"số mũ phải là số nguyên, không quá {MAX_EXPONENT}")
        if isinstance(node.op, ast.Div) and right == 0:
            raise UnsafeExpressionError("chia cho 0")
        return _check(_BINARY[type(node.op)](left, right))
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS:
            raise UnsafeExpressionError("chỉ được gọi min, max, round, floor")
        if node.keywords or not node.args:
            raise UnsafeExpressionError(f"{node.func.id} chỉ nhận tham số không tên")
        args = [_evaluate(a, variables) for a in node.args]
        if node.func.id == "round":
            return _round(args)
        if node.func.id == "floor":
            if len(args) != 1:
                raise UnsafeExpressionError("floor nhận đúng 1 tham số")
            return args[0].to_integral_value(rounding=ROUND_FLOOR)
        return min(args) if node.func.id == "min" else max(args)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        raise UnsafeExpressionError("dấu % chỉ dùng cho phần trăm, đặt ngay sau số hoặc biến")
    raise UnsafeExpressionError(f"không cho phép trong biểu thức: {type(node).__name__}")


def _parse(expression: str) -> ast.Expression:
    if len(expression) > MAX_EXPRESSION_CHARS:
        raise UnsafeExpressionError(f"biểu thức dài quá {MAX_EXPRESSION_CHARS} ký tự")
    try:
        tree = ast.parse(normalize_expression(expression), mode="eval")
    except SyntaxError as exc:
        raise UnsafeExpressionError(f"sai cú pháp: {exc.msg}") from None
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise UnsafeExpressionError("biểu thức quá phức tạp, tách thành nhiều lần tính")
    return tree


_COMPARE: dict[type[ast.cmpop], Callable[[Decimal, Decimal], bool]] = {
    ast.Eq: lambda a, b: a == b,
    ast.NotEq: lambda a, b: a != b,
    ast.Lt: lambda a, b: a < b,
    ast.LtE: lambda a, b: a <= b,
    ast.Gt: lambda a, b: a > b,
    ast.GtE: lambda a, b: a >= b,
}


def _decimals(values: Mapping[str, float]) -> dict[str, Decimal]:
    return {k: _check(_number(v)) for k, v in values.items()}


# Mô hình hay viết hằng logic kiểu JSON (`true`) cho trường hợp luôn áp dụng
_BOOL_NAMES = {"true": True, "false": False}


def _boolean(node: ast.AST) -> bool | None:
    """`True`/`False` hay `true`/`false` thành giá trị logic; nút khác trả None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name) and node.id.lower() in _BOOL_NAMES:
        return _BOOL_NAMES[node.id.lower()]
    return None


def _side(node: ast.AST, variables: dict[str, Decimal]) -> Decimal:
    """Một vế của phép so sánh: hằng logic là 1/0 (`ngay_le == true`), còn lại tính như số học."""
    value = _boolean(node)
    return Decimal(int(value)) if value is not None else _evaluate(node, variables)


def _truth(node: ast.AST, variables: dict[str, Decimal]) -> bool:
    value = _boolean(node)
    if value is not None:
        return value
    if isinstance(node, ast.BoolOp):
        values = [_truth(v, variables) for v in node.values]
        return all(values) if isinstance(node.op, ast.And) else any(values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _truth(node.operand, variables)
    if isinstance(node, ast.Compare):
        left = _side(node.left, variables)
        for op, comparator in zip(node.ops, node.comparators, strict=True):
            compare = _COMPARE.get(type(op))
            if compare is None:
                raise UnsafeExpressionError("chỉ được so sánh bằng ==, !=, <, <=, >, >=")
            right = _side(comparator, variables)
            if not compare(left, right):
                return False
            left = right
        return True
    raise UnsafeExpressionError(
        "điều kiện phải là phép so sánh (==, !=, <, <=, >, >=) nối bằng and, or, not"
    )


def evaluate_condition(expression: str, variables: Mapping[str, float]) -> bool:
    """Xét điều kiện của một trường hợp trong bảng (`so_nam >= 20 and la_nam == 1`); rỗng là luôn
    đúng. Danh sách trắng: phép so sánh, `and`, `or`, `not`, hằng logic `true`/`false` (mọi kiểu
    viết hoa thường, so sánh thì là 1/0); hai vế là biểu thức số học như tool `calculate`. Không dùng
    `eval`; lỗi thì ném `UnsafeExpressionError`."""
    if not expression.strip():
        return True
    tree = _parse(expression)
    with localcontext() as ctx_decimal:
        ctx_decimal.prec = 28
        return _truth(tree.body, _decimals(variables))


def format_number(value: Decimal) -> str:
    """Số dạng đọc được: không ký hiệu khoa học, bỏ số 0 thừa sau dấu chấm."""
    text = f"{value:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _substituted(tree: ast.Expression, variables: dict[str, Decimal]) -> str:
    """Biểu thức đã thay số vào tên biến, để in làm bước tính."""

    class Substitute(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.AST:  # noqa: N802 - tên do ast quy định
            if node.id in variables:
                return ast.Name(id=format_number(variables[node.id]))
            return node

    return ast.unparse(Substitute().visit(tree))


def doc_id_of(passage_id: str) -> str:
    """passage_id có dạng `<doc_id>:<Điều>[:<Khoản>]`; doc_id là phần trước dấu hai chấm đầu."""
    return passage_id.split(":", 1)[0].strip()


def calculate(ctx: ToolContext | None, params: CalculateInput) -> CalculateResult:
    """Tính biểu thức. Không cần cơ sở dữ liệu; nhận `ctx` để cùng chữ ký với các tool khác."""
    base = CalculateResult(
        expression=params.expression,
        variables=params.variables,
        passage_id=params.passage_id,
        doc_id=doc_id_of(params.passage_id),
    )
    if not base.doc_id:
        return base.model_copy(update={"error": "thiếu passage_id của điều luật chứa công thức"})
    try:
        bad = [name for name in params.variables if not _NAME_RE.match(name)]
        if bad:
            raise UnsafeExpressionError(f"tên biến phải là chữ không dấu, số, gạch dưới: {bad}")
        variables = {k: _check(_number(v)) for k, v in params.variables.items()}
        tree = _parse(params.expression)
        with localcontext() as ctx_decimal:
            ctx_decimal.prec = 28
            value = _evaluate(tree, variables)
    except UnsafeExpressionError as exc:
        return base.model_copy(update={"error": str(exc)})
    except (InvalidOperation, DecimalException, OverflowError) as exc:
        return base.model_copy(update={"error": f"không tính được: {type(exc).__name__}"})

    text = format_number(value)
    steps = []
    if variables:
        steps.append(
            "Thay số: " + ", ".join(f"{k} = {format_number(v)}" for k, v in variables.items())
        )
    steps.append(f"{_substituted(tree, variables)} = {text}")
    return base.model_copy(update={"result": float(value), "result_text": text, "steps": steps})
