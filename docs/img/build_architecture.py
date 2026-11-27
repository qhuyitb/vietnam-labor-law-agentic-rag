"""Sinh sơ đồ kiến trúc động `docs/img/architecture.svg` cho README.

SVG viết tay, không phụ thuộc thư viện: CSS animation cho dây chạy và node sáng lần lượt,
SMIL `animateMotion` cho chấm đi theo đường một câu hỏi. Thời điểm node sáng tính từ quãng
đường chấm đã đi, nên dời ô nào thì chỉ sửa toạ độ ở đây rồi chạy lại:

    python docs/img/build_architecture.py

Icon trong `docs/img/icons/`: logo công nghệ lấy từ Simple Icons (CC0), icon chung lấy từ
Lucide (ISC); cả hai đều là SVG khung 24x24.
"""

from __future__ import annotations

import re
from html import escape
from math import dist
from pathlib import Path

OUT = Path(__file__).with_name("architecture.svg")
ICONS = Path(__file__).with_name("icons")
W, H = 1440, 960
PERIOD = 32.0  # giây cho một vòng animation
TRAVEL = 0.9  # phần chu kỳ chấm đi hết đường, phần còn lại chấm mờ dần

C = {
    "app": "#38bdf8",
    "llm": "#a78bfa",
    "tool": "#fbbf24",
    "guard": "#34d399",
    "model": "#f472b6",
    "store": "#60a5fa",
    "pipe": "#fb923c",
    "muted": "#64748b",
    "rose": "#fb7185",
    "text": "#e2e8f0",
    "sub": "#94a3b8",
    "card": "#0f1830",
    "panel": "#111a2e",
    "line": "#22304d",
}
# Màu thương hiệu cho logo; logo màu đen (Next.js) vẽ bằng màu chữ để thấy trên nền tối.
BRAND = {
    "nextdotjs": "#f8fafc",
    "fastapi": "#05998b",
    "redis": "#ff4438",
    "postgresql": "#6b8fef",
    "qdrant": "#dc244c",
    "nvidia": "#76b900",
    "docker": "#2496ed",
    "githubactions": "#2088ff",
    "prometheus": "#e6522c",
    "grafana": "#f46800",
    "cloudflare": "#f38020",
    "apacheairflow": "#017cee",
    "github": "#f8fafc",
    "huggingface": "#ffd21e",
}
SANS = "Inter, 'Segoe UI', system-ui, -apple-system, Roboto, 'Helvetica Neue', Arial, sans-serif"
MONO = "'JetBrains Mono', 'SFMono-Regular', Menlo, Consolas, 'Liberation Mono', monospace"

out: list[str] = []
glows: list[tuple[int, tuple[float, float]]] = []  # (vị trí vệt sáng trong out, điểm chấm đi qua)


def t(x: float, y: float, s: str, size: int = 12, color: str = C["text"], **kw: str) -> None:
    """Một dòng chữ; kw thêm thuộc tính, ví dụ anchor='middle', weight='600', mono='1'."""
    anchor = kw.get("anchor", "start")
    weight = kw.get("weight", "400")
    family = MONO if kw.get("mono") else SANS
    out.append(
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
        f'font-weight="{weight}" font-family="{family}">{escape(s)}</text>'
    )


def rect(
    x: float, y: float, w: float, h: float, stroke: str, fill: str = C["card"], **kw: str
) -> None:
    """Ô bo góc."""
    rx = kw.get("rx", "10")
    extra = kw.get("extra", "")
    out.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="1.4" {extra}/>'
    )


def glow(
    x: float, y: float, w: float, h: float, color: str, at: tuple[float, float], rx: int = 10
) -> None:
    """Vệt sáng quanh ô, bật lên khi chấm đi qua điểm `at` (delay tính ở cuối)."""
    svg = (
        f'<rect class="g" style="animation-delay:{{delay}}s" x="{x - 3}" y="{y - 3}" '
        f'width="{w + 6}" height="{h + 6}" rx="{rx + 3}" fill="none" stroke="{color}" '
        f'stroke-width="3" filter="url(#blur)"/>'
    )
    out.append(svg)
    glows.append((len(out) - 1, at))


def node(x: float, y: float, w: float, h: float, label: str, sub: str, color: str, at=None) -> None:
    """Node của graph: tên bằng monospace, dòng phụ nhỏ bên dưới."""
    if at:
        glow(x, y, w, h, color, at)
    rect(x, y, w, h, color, extra='stroke-opacity="0.85"')
    out.append(f'<rect x="{x}" y="{y + 8}" width="3" height="{h - 16}" rx="1.5" fill="{color}"/>')
    cy = y + h / 2
    if sub:
        t(x + w / 2, cy - 2, label, 12, C["text"], anchor="middle", weight="600", mono="1")
        t(x + w / 2, cy + 13, sub, 10, C["sub"], anchor="middle")
    else:
        t(x + w / 2, cy + 4, label, 12, C["text"], anchor="middle", weight="600", mono="1")


def icon(name: str, x: float, y: float, size: float, color: str | None = None) -> None:
    """Chèn icon 24x24 ở góc trên trái (x, y); logo dùng màu BRAND, icon nét dùng `color`."""
    src = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
    inner = re.sub(r"<title>.*?</title>", "", src.split(">", 1)[1].rsplit("</svg>", 1)[0])
    if "<svg" in inner:  # file Lucide có comment license đứng trước thẻ svg
        inner = inner.split("<svg", 1)[1].split(">", 1)[1]
    if 'stroke="currentColor"' in src:
        g = f'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
    else:
        g = f'fill="{BRAND.get(name, color)}"'
    out.append(
        f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 24 24">'
        f"<g {g}>{' '.join(inner.split())}</g></svg>"
    )


def card(
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subs: list[str],
    color: str,
    ico: str,
    at=None,
) -> None:
    """Ô thành phần hạ tầng: icon, tiêu đề và vài dòng mô tả."""
    if at:
        glow(x, y, w, h, color, at)
    rect(x, y, w, h, color, extra='stroke-opacity="0.75"')
    icon(ico, x + 14, y + 10, 17, color)
    t(x + 38, y + 24, title, 14, C["text"], weight="600")
    for i, s in enumerate(subs):
        t(x + 16, y + 42 + i * 15, s, 11, C["sub"])


def rounded(pts: list[tuple[float, float]], r: float = 8) -> str:
    """Đường gấp khúc có góc bo bán kính r (bé hơn nếu đoạn ngắn)."""
    d = f"M{pts[0][0]},{pts[0][1]}"
    for (x0, y0), (x1, y1), (x2, y2) in zip(pts, pts[1:], pts[2:], strict=False):
        r1 = min(r, dist((x0, y0), (x1, y1)) / 2, dist((x1, y1), (x2, y2)) / 2)
        a = r1 / dist((x0, y0), (x1, y1))
        b = r1 / dist((x1, y1), (x2, y2))
        d += f" L{x1 - (x1 - x0) * a:.1f},{y1 - (y1 - y0) * a:.1f}"
        d += f" Q{x1},{y1} {x1 + (x2 - x1) * b:.1f},{y1 + (y2 - y1) * b:.1f}"
    return d + f" L{pts[-1][0]},{pts[-1][1]}"


def edge(
    pts: list[tuple[float, float]], color: str, kind: str = "flow", arrow: str = "end"
) -> None:
    """Dây nhiều đoạn (góc bo nếu có); kind: flow (chạy), slow (chạy chậm), dash (nét đứt đứng
    yên cho triển khai, quan sát); arrow: end, both hoặc none."""
    d = rounded(pts)
    cls = {"flow": "flow", "slow": "flow slow", "dash": ""}[kind]
    style = 'stroke-dasharray="3 4"' if kind == "dash" else ""
    mid = color.lstrip("#")
    m = ""
    if arrow in ("end", "both"):
        m += f' marker-end="url(#m{mid})"'
    if arrow == "both":
        m += f' marker-start="url(#s{mid})"'
    out.append(
        f'<path class="{cls}" d="{d}" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round" {style}{m}/>'
    )


def label(
    x: float, y: float, s: str, color: str = C["sub"], anchor: str = "middle", bg: str = "#0d1526"
) -> None:
    """Nhãn nhỏ cạnh dây, có nền để không đè lên nét."""
    w = len(s) * 5.9 + 8
    bx = {"middle": x - w / 2, "start": x - 4, "end": x - w + 4}[anchor]
    out.append(
        f'<rect x="{bx}" y="{y - 10}" width="{w}" height="14" rx="3" fill="{bg}" opacity="0.92"/>'
    )
    t(x, y, s, 10, color, anchor=anchor)


# ---------------------------------------------------------------- tiêu đề, chú thích
t(30, 44, "Agentic RAG tra cứu pháp luật lao động Việt Nam", 20, C["text"], weight="700")
t(
    30,
    66,
    "Vòng đời một câu hỏi: Agent tự chọn tool, các node bắt buộc lọc hiệu lực, chấm ngữ cảnh và kiểm trích dẫn.",
    12,
    C["sub"],
)
lx = 950
for i, (name, col) in enumerate(
    [
        ("node gọi LLM", C["llm"]),
        ("node kiểm soát", C["guard"]),
        ("tool", C["tool"]),
        ("pipeline dữ liệu", C["pipe"]),
    ]
):
    x = lx + i * 118
    out.append(f'<rect x="{x}" y="30" width="10" height="10" rx="2" fill="{col}"/>')
    t(x + 16, 39, name, 11, C["sub"])
for i, (name, col, dash) in enumerate(
    [
        ("luồng câu hỏi", C["app"], "5 4"),
        ("gọi mô hình", C["model"], "5 4"),
        ("đọc dữ liệu", C["store"], "5 4"),
        ("triển khai, quan sát", C["muted"], "3 3"),
    ]
):
    x = lx + i * 118
    out.append(
        f'<line x1="{x}" y1="57" x2="{x + 12}" y2="57" stroke="{col}" stroke-width="2" stroke-dasharray="{dash}"/>'
    )
    t(x + 18, 61, name, 11, C["sub"])

# ---------------------------------------------------------------- hàng trên: bên ngoài máy cá nhân
card(30, 110, 170, 56, "Người dùng", ["hỏi bằng tiếng Việt"], C["app"], "user", at=(100, 138))

card(260, 110, 180, 56, "GitHub Actions", ["lint · test · build"], C["muted"], "githubactions")
card(480, 110, 160, 56, "GHCR", ["image api và web"], C["muted"], "github")
edge([(440, 138), (480, 138)], C["muted"], "dash")

rect(700, 92, 420, 120, C["model"], C["card"], extra='stroke-opacity="0.75"')
icon("nvidia", 714, 101, 18)
t(738, 115, "GPU thuê theo buổi", 14, C["text"], weight="600")
t(880, 115, "1 card 24GB · dùng xong terminate", 10, C["sub"])
glow(715, 132, 230, 56, C["model"], (455, 469))
rect(715, 132, 230, 56, C["model"], "#1a1430", rx="8", extra='stroke-opacity="0.6"')
t(727, 155, "vLLM · Qwen3-14B AWQ", 12, C["text"], weight="600", mono="1")
t(727, 173, "tool calling · JSON schema · 16k", 10, C["sub"])
rect(960, 132, 145, 56, C["model"], "#1a1430", rx="8", extra='stroke-opacity="0.6"')
t(972, 155, "TEI reranker", 12, C["text"], weight="600", mono="1")
t(972, 173, "bge-reranker-v2-m3", 10, C["sub"])

card(
    1160, 110, 240, 56, "Langfuse Cloud", ["trace từng node, từng lượt tool"], C["sub"], "activity"
)

# ---------------------------------------------------------------- khung Docker Compose (máy cá nhân)
# Khung có khoét ở đáy quanh ô Hugging Face: HF cùng hàng Qdrant, PostgreSQL nhưng nằm ngoài máy.
frame = [
    (200, 230),
    (1350, 230),
    (1350, 810),
    (605, 810),
    (605, 715),
    (415, 715),
    (415, 810),
    (20, 810),
    (20, 230),
    (200, 230),
]
out.append(
    f'<path d="{rounded(frame, 14)} Z" fill="#0d1526" stroke="#2496ed" stroke-width="1.4" '
    f'stroke-opacity="0.5" stroke-dasharray="6 5"/>'
)
icon("docker", 222, 240, 16)
t(244, 253, "DOCKER COMPOSE", 11, "#2496ed", weight="700")
t(356, 253, "máy cá nhân · API stateless, state bền ở PostgreSQL", 11, C["sub"])
edge([(560, 166), (560, 230)], C["muted"], "dash")
label(568, 200, "pull image", anchor="start")

# Cloudflare Tunnel nằm trên viền khung: request từ Internet đi qua đây vào máy cá nhân.
card(30, 210, 170, 40, "Cloudflare Tunnel", [], "#f38020", "cloudflare", at=(100, 230))

# cột vào: Next.js, FastAPI (dây vào graph, refused và stream về đều nằm ngang)
card(30, 290, 170, 56, "Next.js", ["chat · trang quản trị"], C["app"], "nextdotjs", at=(100, 318))
card(
    30,
    386,
    180,
    190,
    "FastAPI",
    [
        "stateless",
        "SSE /stream từng bước",
        "embed câu hỏi BGE-M3 (CPU)",
        "Agent chạy trong tiến trình",
        "/resume sau khi hỏi lại",
        "rate limit qua Redis",
    ],
    C["app"],
    "fastapi",
    at=(100, 410),
)
for y0, y1 in ((166, 210), (250, 290), (346, 386)):
    edge([(100, y0), (100, y1)], C["app"])
    edge([(130, y1), (130, y0)], C["app"], "slow")
label(140, 370, "SSE", anchor="start")

# ---------------------------------------------------------------- khung Agent
rect(250, 280, 1080, 420, C["line"], C["panel"], rx="14")
t(270, 302, "AGENT", 11, C["llm"], weight="700")
t(320, 302, "LangGraph StateGraph · lõi ReAct · 11 node", 11, C["sub"])

# khay 8 tool, thẳng trên agent_retrieve
rect(270, 318, 640, 88, C["tool"], "#16182a", extra='stroke-opacity="0.45" stroke-dasharray="3 4"')
t(282, 334, "8 TOOL · Agent tự chọn gọi, tối đa 12 lượt mỗi câu hỏi", 10, C["tool"], weight="600")
tools = [
    "search_legal",
    "keyword_search",
    "get_document",
    "get_document_status",
    "get_related_documents",
    "lookup_definition",
    "check_source",
    "calculate",
]
for i, name in enumerate(tools):
    x, y = 282 + (i % 4) * 156, 344 + (i // 4) * 30
    if i == 0:
        glow(x, y, 148, 26, C["tool"], (710, 406), rx=6)
    rect(x, y, 148, 26, C["tool"], "#1b1a1f", rx="6", extra='stroke-opacity="0.55"')
    t(x + 74, y + 17, name, 11, "#fde68a", anchor="middle", mono="1")

# hàng 1 (trái sang phải)
# contextualize, route, plan: 3 node của thiết kế, chạy chung 1 lượt gọi LLM (node intake trong code)
rect(
    270,
    436,
    330,
    66,
    C["llm"],
    "none",
    rx="12",
    extra='stroke-opacity="0.6" stroke-dasharray="3 4"',
)
t(282, 430, "1 lượt gọi LLM · node intake trong code", 10, C["llm"])
node(280, 446, 116, 46, "contextualize", "viết lại câu hỏi", C["llm"], at=(338, 469))
node(420, 446, 70, 46, "route", "phân loại", C["llm"], at=(455, 469))
node(514, 446, 76, 46, "plan", "tách câu con", C["llm"], at=(552, 469))
node(630, 446, 160, 46, "agent_retrieve", "ReAct · ≤4 lượt tool / vòng", C["llm"], at=(710, 469))
node(820, 446, 150, 46, "filter_validity", "hiệu lực 2 cấp · as_of", C["guard"], at=(895, 469))
node(1000, 446, 100, 46, "rerank", "cross-encoder", C["guard"], at=(1050, 469))
node(1130, 446, 130, 46, "grade_context", "3 mức kiểu CRAG", C["guard"], at=(1195, 469))
node(1125, 340, 140, 46, "expand_or_rewrite", "≤3 vòng ngoài", C["llm"])
# hàng 2 (phải sang trái)
node(1130, 530, 130, 46, "generate", "trích dẫn từng ý", C["llm"], at=(1195, 553))
node(900, 530, 190, 46, "verify_citations", "tất định, không dùng LLM", C["guard"], at=(995, 553))
node(710, 530, 150, 46, "self_critique", "kiểu Self-RAG", C["guard"], at=(785, 553))


def pill(x: float, y: float, w: float, name: str, col: str, at=None) -> None:
    """Một loại kết quả (outcome) dạng viên thuốc."""
    if at:
        glow(x, y, w, 28, col, at, rx=14)
    rect(x, y, w, 28, col, C["card"], rx="14", extra='stroke-opacity="0.8"')
    t(x + w / 2, y + 18, name, 11, C["text"], anchor="middle", mono="1")


pill(570, 539, 110, "answered", C["guard"], at=(625, 553))
pill(880, 610, 160, "no_basis → leo thang", C["rose"])
pill(880, 654, 160, "clarify · hỏi lại", C["tool"])

# dây trong khung Agent: đường chính đều thẳng
for x0, x1 in ((396, 420), (490, 514), (590, 630), (790, 820), (970, 1000), (1100, 1130)):
    edge([(x0, 469), (x1, 469)], C["app"])
edge([(710, 446), (710, 406)], C["tool"], "flow", "both")
edge([(1195, 492), (1195, 530)], C["app"])
label(1203, 515, "đủ căn cứ", C["guard"], anchor="start", bg=C["panel"])
edge([(1130, 553), (1090, 553)], C["app"])
edge([(900, 553), (860, 553)], C["app"])
edge([(710, 553), (680, 553)], C["app"])
# vòng CRAG: lên expand_or_rewrite rồi quay về agent_retrieve
edge([(1195, 446), (1195, 386)], C["tool"], "slow")
label(1203, 420, "chưa đủ, còn vòng", C["tool"], anchor="start", bg=C["panel"])
edge([(1140, 386), (1140, 426), (780, 426), (780, 446)], C["tool"], "slow")
# hết vòng: sang nhóm clarify / no_basis
# hết vòng: hai nhánh riêng, kênh trong sang no_basis, kênh ngoài sang clarify (không cắt nhau)
edge([(1260, 484), (1280, 484), (1280, 624), (1040, 624)], C["rose"], "slow")
label(1160, 628, "hết vòng, không dùng được", C["rose"], bg=C["panel"])
edge([(1260, 472), (1298, 472), (1298, 668), (1040, 668)], C["tool"], "slow")
label(1169, 672, "hết vòng, mơ hồ", C["tool"], bg=C["panel"])

# vào graph và stream về
edge([(210, 469), (280, 469)], C["app"])
# route từ chối câu ngoài phạm vi: trả thẳng về API
edge([(455, 492), (455, 520), (210, 520)], C["muted"], "slow")
label(330, 524, "refused · ngoài phạm vi", bg=C["panel"])
edge([(570, 553), (210, 553)], C["app"], "slow")
label(400, 547, "stream kết quả về giao diện", C["app"], bg=C["panel"])

# lên GPU và Langfuse, thẳng đứng
edge([(830, 280), (830, 188)], C["model"], "flow", "both")
label(838, 258, "LLM", C["model"], anchor="start")
edge([(1032, 280), (1032, 188)], C["model"], "flow", "both")
label(1040, 258, "rerank", C["model"], anchor="start")
edge([(1220, 280), (1220, 166)], C["muted"], "dash")
label(1228, 258, "trace", anchor="start")

# ---------------------------------------------------------------- lưu trữ trong Docker Compose
card(30, 616, 130, 52, "Redis", ["cache · rate limit"], C["muted"], "redis")
card(30, 700, 180, 52, "Giám sát", ["Prometheus · Grafana · Locust"], C["muted"], "prometheus")
edge([(95, 576), (95, 616)], C["muted"], "dash", "both")
edge([(190, 700), (190, 576)], C["muted"], "dash")
label(182, 690, "metrics · đo tải", anchor="end")

card(960, 730, 140, 60, "Qdrant", ["dense + sparse"], C["store"], "qdrant", at=(710, 406))
card(1140, 730, 140, 60, "PostgreSQL", ["văn bản · hiệu lực"], C["store"], "postgresql")
edge([(1030, 700), (1030, 730)], C["store"])
edge([(1210, 700), (1210, 730)], C["store"])

# ---------------------------------------------------------------- pipeline dữ liệu
rect(20, 830, 1400, 108, C["line"], C["panel"], rx="14")
icon("apacheairflow", 36, 841, 17)
t(60, 854, "PIPELINE DỮ LIỆU", 11, C["pipe"], weight="700")
t(172, 854, "Airflow điều phối · ~2.150 văn bản, ~32.700 chunk", 11, C["sub"])
steps = [
    ("vbpl.vn", "gateway JSON", 38, 125),
    ("discover", "lần theo quan hệ", 198, 100),
    ("crawl", "resume được", 333, 90),
    ("data/raw", "không bao giờ xóa", 458, 105),
    ("process", "clean · parse · chunk", 598, 165),
    ("knowledge", "hiệu lực · thuật ngữ", 798, 135),
    ("index", "BGE-M3 · GPU", 970, 120),
    ("load-db", "18 bảng", 1155, 110),
]
for i, (name, sub, x, w) in enumerate(steps):
    node(x, 872, w, 46, name, sub, C["pipe"])
    if i:
        px, pw = steps[i - 1][2], steps[i - 1][3]
        edge([(px + pw, 895), (x, 895)], C["pipe"], "slow")
edge([(1030, 872), (1030, 790)], C["pipe"], "slow")
edge([(1210, 872), (1210, 790)], C["pipe"], "slow")
# data/raw và snapshot index đẩy lên Hugging Face (make data-push, index-push); cả nhóm dùng make data-pull
card(440, 730, 140, 60, "Hugging Face", ["raw + snapshot index"], "#ffd21e", "huggingface")
edge([(510, 872), (510, 790)], C["muted"], "dash")

# ---------------------------------------------------------------- đường chấm đi và thời điểm sáng
# Vòng đời một câu hỏi: người dùng → tunnel → Next.js → FastAPI → graph → answered → stream về.
path = [
    (100, 138),
    (100, 469),
    (710, 469),
    (710, 406),
    (710, 469),
    (1195, 469),
    (1195, 553),
    (625, 553),
    (130, 553),
    (130, 138),
]
cum = [0.0]
for a, b in zip(path, path[1:], strict=False):
    cum.append(cum[-1] + dist(a, b))
total = cum[-1]


def arrive(p: tuple[float, float]) -> float:
    """Giây trong chu kỳ khi chấm tới điểm p (điểm phải nằm trên đường, lấy lần đầu đi qua)."""
    for (a, b), d0 in zip(zip(path, path[1:], strict=False), cum, strict=False):
        seg = dist(a, b)
        if abs(dist(a, p) + dist(p, b) - seg) < 0.5:
            return (d0 + dist(a, p)) / total * TRAVEL * PERIOD
    raise ValueError(f"điểm {p} không nằm trên đường chấm đi")


for i, at in glows:
    out[i] = out[i].replace("{delay}", f"{max(arrive(at) - 0.2, 0):.2f}")
d = "M" + " L".join(f"{x},{y}" for x, y in path)


def orb(r: float, opacity: float, lag: float) -> str:
    """Một hạt của chấm: đầu là hạt lớn nhất, đuôi là các hạt nhỏ dần đi trễ `lag` giây."""
    return f"""
<g opacity="0">
  <circle r="{r}" fill="url(#orb)" opacity="{opacity}"/>
  <animateMotion begin="{lag}s" dur="{PERIOD}s" repeatCount="indefinite" calcMode="linear"
    keyPoints="0;1;1" keyTimes="0;{TRAVEL};1" path="{d}"/>
  <animate attributeName="opacity" begin="{lag}s" dur="{PERIOD}s" repeatCount="indefinite"
    values="0;1;1;0;0" keyTimes="0;0.01;{TRAVEL - 0.005};{TRAVEL + 0.02};1"/>
</g>"""


# vẽ đuôi trước để đầu nằm trên cùng
TAIL = 10  # số hạt đuôi, mỗi hạt trễ 0,03 s (khoảng 4 px) sau hạt trước
packet = "".join(
    orb(2 + 4.5 * (1 - k / TAIL), 0.5 * (1 - k / TAIL), round(0.03 * k, 2))
    for k in range(TAIL, 0, -1)
)
packet += orb(8, 1, 0)
rise, fade = 0.3 / PERIOD * 100, 2.2 / PERIOD * 100

markers = []
for col in dict.fromkeys(C[k] for k in ("app", "tool", "model", "store", "pipe", "muted", "rose")):
    mid = col.lstrip("#")
    markers.append(
        f'<marker id="m{mid}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto"><path d="M0,1 L9,5 L0,9 z" fill="{col}"/></marker>'
        f'<marker id="s{mid}" viewBox="0 0 10 10" refX="1.5" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto"><path d="M10,1 L1,5 L10,9 z" fill="{col}"/></marker>'
    )

style = f"""
.flow {{ stroke-dasharray: 6 6; animation: dash 0.9s linear infinite; }}
.slow {{ animation-duration: 1.8s; }}
@keyframes dash {{ to {{ stroke-dashoffset: -12; }} }}
.g {{ opacity: 0; animation: glow {PERIOD}s linear infinite; }}
@keyframes glow {{ 0% {{ opacity: 0; }} {rise:.2f}% {{ opacity: 1; }} {fade:.2f}% {{ opacity: 0; }} 100% {{ opacity: 0; }} }}
@media (prefers-reduced-motion: reduce) {{ .flow, .g {{ animation: none; }} }}
"""

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc">
<title id="title">Kiến trúc hệ thống Agentic RAG tra cứu pháp luật lao động Việt Nam</title>
<desc id="desc">Câu hỏi đi từ người dùng qua Next.js, FastAPI vào graph LangGraph 11 node (contextualize, route, plan, agent_retrieve với 8 tool, filter_validity, rerank, grade_context, expand_or_rewrite, generate, verify_citations, self_critique), dùng Qwen3-14B trên vLLM, Qdrant và PostgreSQL; kho dữ liệu dựng từ vbpl.vn bằng pipeline do Airflow điều phối; phần chạy trên máy cá nhân đóng trong Docker Compose, image build bằng GitHub Actions lên GHCR. Sinh bởi docs/img/build_architecture.py.</desc>
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0b1220"/><stop offset="1" stop-color="#0d1526"/></linearGradient>
<radialGradient id="orb"><stop offset="0" stop-color="#ffffff"/><stop offset="0.35" stop-color="#e0f2fe"/><stop offset="0.6" stop-color="#38bdf8" stop-opacity="0.75"/><stop offset="1" stop-color="#38bdf8" stop-opacity="0"/></radialGradient>
<filter id="blur" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="3.5"/></filter>
{"".join(markers)}
<style>{style}</style>
</defs>
<rect width="{W}" height="{H}" rx="18" fill="url(#bg)"/>
{chr(10).join(out)}
{packet}
</svg>
"""

OUT.write_text(svg, encoding="utf-8")
print(f"wrote {OUT} ({len(svg) / 1024:.1f} KB, {len(glows)} vệt sáng)")
