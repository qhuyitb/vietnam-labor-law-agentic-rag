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
W, H = 1280, 750
PERIOD = 26.0  # giây cho một vòng animation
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


def edge(
    pts: list[tuple[float, float]], color: str, kind: str = "flow", arrow: str = "end"
) -> None:
    """Dây nhiều đoạn; kind: flow (chạy), slow (chạy chậm), dash (nét đứt đứng yên)."""
    d = "M" + " L".join(f"{x},{y}" for x, y in pts)
    cls = {"flow": "flow", "slow": "flow slow", "dash": ""}[kind]
    style = 'stroke-dasharray="4 5"' if kind == "dash" else ""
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
    x: float, y: float, s: str, color: str = C["sub"], anchor: str = "middle", bg: str = "#0c1424"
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
    "Một câu hỏi đi qua graph 11 node: Agent tự chọn tool, các node bắt buộc lọc hiệu lực, chấm ngữ cảnh và kiểm trích dẫn.",
    12,
    C["sub"],
)
lx = 905
for i, (name, col) in enumerate(
    [("node gọi LLM", C["llm"]), ("node kiểm soát", C["guard"]), ("tool", C["tool"])]
):
    x = lx + i * 120
    out.append(f'<rect x="{x}" y="30" width="10" height="10" rx="2" fill="{col}"/>')
    t(x + 16, 39, name, 11, C["sub"])
for i, (name, col, dash) in enumerate(
    [
        ("luồng câu hỏi", C["app"], ""),
        ("dữ liệu", C["store"], ""),
        ("ghi / quan sát", C["muted"], "4 5"),
    ]
):
    x = lx + i * 120
    out.append(
        f'<line x1="{x}" y1="57" x2="{x + 12}" y2="57" stroke="{col}" stroke-width="2" stroke-dasharray="{dash}"/>'
    )
    t(x + 18, 61, name, 11, C["sub"])

# ---------------------------------------------------------------- cột trái: người dùng -> API
card(
    30,
    100,
    200,
    56,
    "Người dùng",
    ["hỏi bằng tiếng Việt tự nhiên"],
    C["app"],
    "user",
    at=(115, 128),
)
card(30, 200, 200, 56, "Next.js", ["chat · trang quản trị"], C["app"], "nextdotjs", at=(115, 228))
card(
    30,
    300,
    200,
    64,
    "FastAPI",
    ["stateless · SSE /stream", "embed câu hỏi BGE-M3 (CPU)"],
    C["app"],
    "fastapi",
    at=(115, 316),
)
card(30, 420, 200, 56, "Redis", ["cache truy xuất · rate limit"], C["muted"], "redis")

edge([(115, 156), (115, 200)], C["app"])
edge([(145, 200), (145, 156)], C["app"], "slow")
label(178, 182, "Cloudflare Tunnel", anchor="start")
icon("cloudflare", 157, 171, 15)
edge([(115, 256), (115, 300)], C["app"])
edge([(145, 300), (145, 256)], C["app"], "slow")
label(176, 282, "SSE từng bước", anchor="start")
edge([(130, 364), (130, 420)], C["muted"], "dash", "both")

# ---------------------------------------------------------------- khung Agent
rect(270, 80, 680, 455, C["line"], C["panel"], rx="14")
t(290, 104, "AGENT", 11, C["llm"], weight="700")
t(340, 104, "LangGraph StateGraph · lõi ReAct · 11 node", 11, C["sub"])

# khay 8 tool
rect(290, 116, 640, 92, C["tool"], "#16182a", extra='stroke-opacity="0.45" stroke-dasharray="3 4"')
t(302, 132, "8 TOOL · Agent tự chọn gọi, tối đa 12 lượt mỗi câu hỏi", 10, C["tool"], weight="600")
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
    x, y = 302 + (i % 4) * 156, 140 + (i // 4) * 32
    if i == 0:
        glow(x, y, 148, 26, C["tool"], (660, 208), rx=6)
    rect(x, y, 148, 26, C["tool"], "#1b1a1f", rx="6", extra='stroke-opacity="0.55"')
    t(x + 74, y + 17, name, 11, "#fde68a", anchor="middle", mono="1")

# các node
node(
    290, 228, 230, 46, "contextualize · route · plan", "gộp 1 lượt gọi LLM", C["llm"], at=(405, 251)
)
node(560, 228, 200, 46, "agent_retrieve", "ReAct · ≤4 lượt tool / vòng", C["llm"], at=(660, 251))
node(790, 228, 140, 46, "expand_or_rewrite", "≤3 vòng ngoài", C["llm"])
node(290, 312, 170, 46, "filter_validity", "hiệu lực 2 cấp · as_of", C["guard"], at=(375, 335))
node(490, 312, 120, 46, "rerank", "bge-reranker-v2-m3", C["guard"], at=(550, 335))
node(640, 312, 170, 46, "grade_context", "3 mức kiểu CRAG", C["guard"], at=(725, 335))
node(290, 396, 130, 46, "generate", "trích dẫn từng ý", C["llm"], at=(355, 419))
node(450, 396, 180, 46, "verify_citations", "tất định, không dùng LLM", C["guard"], at=(540, 419))
node(660, 396, 150, 46, "self_critique", "kiểu Self-RAG", C["guard"], at=(735, 419))

# outcome
outs = [
    ("answered", C["guard"], 105),
    ("clarify · HITL", C["tool"], 115),
    ("refused", C["muted"], 95),
    ("no_basis", C["rose"], 100),
]
x = 290
for i, (name, col, w) in enumerate(outs):
    if i == 0:
        glow(x, 480, w, 28, col, (342, 480), rx=14)
    rect(x, 480, w, 28, col, C["card"], rx="14", extra='stroke-opacity="0.8"')
    t(x + w / 2, 498, name, 11, C["text"], anchor="middle", mono="1")
    x += w + 10
t(745, 492, "no_basis → hàng đợi leo thang,", 10, C["sub"])
t(745, 506, "admin xem; không bịa căn cứ", 10, C["sub"])

# dây trong khung Agent
edge([(520, 251), (560, 251)], C["app"])
edge([(660, 228), (660, 208)], C["tool"], "flow", "both")
edge([(660, 274), (660, 293), (375, 293), (375, 312)], C["app"])
edge([(460, 335), (490, 335)], C["app"])
edge([(610, 335), (640, 335)], C["app"])
edge([(810, 335), (860, 335), (860, 274)], C["tool"], "slow")
edge([(790, 251), (760, 251)], C["tool"], "slow")
label(868, 300, "mơ hồ", C["tool"], anchor="start", bg=C["panel"])
edge([(725, 358), (725, 377), (355, 377), (355, 396)], C["app"])
label(540, 381, "đủ căn cứ", C["guard"], bg=C["panel"])
edge([(420, 419), (450, 419)], C["app"])
edge([(630, 419), (660, 419)], C["app"])
edge([(735, 442), (735, 462), (342, 462), (342, 480)], C["app"])

# vào và ra khỏi graph
edge([(230, 316), (250, 316), (250, 251), (290, 251)], C["app"])
edge([(290, 494), (258, 494), (258, 350), (230, 350)], C["app"], "slow")
label(258, 430, "stream", C["app"])

# ---------------------------------------------------------------- cột phải: mô hình và lưu trữ
rect(985, 90, 265, 150, C["model"], C["card"], extra='stroke-opacity="0.75"')
icon("nvidia", 999, 100, 18)
t(1023, 114, "GPU thuê theo buổi", 14, C["text"], weight="600")
t(1001, 131, "1 card 24GB · tạo pod, dùng xong terminate", 10, C["sub"])
glow(1000, 140, 235, 42, C["model"], (1000, 161))
rect(1000, 140, 235, 42, C["model"], "#1a1430", rx="8", extra='stroke-opacity="0.6"')
t(1012, 157, "vLLM · Qwen3-14B AWQ", 12, C["text"], weight="600", mono="1")
t(1012, 173, "tool calling · JSON schema · 16k", 10, C["sub"])
rect(1000, 190, 235, 38, C["model"], "#1a1430", rx="8", extra='stroke-opacity="0.6"')
t(1012, 213, "TEI · bge-reranker-v2-m3", 12, C["text"], weight="600", mono="1")

card(985, 262, 265, 52, "Langfuse", ["trace từng node, từng lượt tool"], C["sub"], "activity")
card(
    985,
    360,
    125,
    80,
    "Qdrant",
    ["BGE-M3 dense", "+ sparse, RRF"],
    C["store"],
    "qdrant",
    at=(985, 400),
)
card(
    1125,
    360,
    125,
    80,
    "PostgreSQL",
    ["văn bản · hiệu lực", "state · leo thang"],
    C["store"],
    "postgresql",
)

edge([(950, 161), (1000, 161)], C["model"], "flow", "both")
label(967, 152, "LLM", C["model"])
edge([(950, 209), (1000, 209)], C["model"], "flow", "both")
label(967, 200, "rerank", C["model"])
edge([(950, 288), (985, 288)], C["muted"], "dash")
edge([(950, 400), (985, 400)], C["store"], "flow", "both")
label(967, 391, "hybrid", C["store"])
edge([(950, 337), (1187, 337), (1187, 360)], C["store"], "flow", "both")
label(1070, 341, "tra văn bản, hiệu lực", C["store"])

# ---------------------------------------------------------------- pipeline dữ liệu
rect(30, 570, 1220, 108, C["line"], C["panel"], rx="14")
icon("apacheairflow", 46, 581, 17)
t(70, 594, "PIPELINE DỮ LIỆU", 11, C["pipe"], weight="700")
t(
    182,
    594,
    "Airflow điều phối, mỗi task gọi một lệnh make · ~2.150 văn bản, ~32.700 chunk (1 Điều, tách Khoản khi dài)",
    11,
    C["sub"],
)
steps = [
    ("vbpl.vn", "gateway JSON", 48, 125),
    ("discover", "lần theo quan hệ", 213, 95),
    ("crawl", "resume được", 348, 85),
    ("data/raw", "không bao giờ xóa", 473, 100),
    ("process", "clean · parse · chunk", 613, 165),
    ("knowledge", "hiệu lực · thuật ngữ", 818, 130),
    ("index", "BGE-M3 · GPU", 988, 120),
    ("load-db", "18 bảng", 1132, 110),
]
for i, (name, sub, x, w) in enumerate(steps):
    node(x, 612, w, 46, name, sub, C["pipe"])
    if i:
        px, pw = steps[i - 1][2], steps[i - 1][3]
        edge([(px + pw, 635), (x, 635)], C["pipe"], "slow")
edge([(1048, 612), (1048, 440)], C["pipe"], "slow")
edge([(1187, 612), (1187, 440)], C["pipe"], "slow")

# ---------------------------------------------------------------- chân trang
foot = [
    ("Docker Compose trên máy cá nhân", ["docker"]),
    ("Qwen3-14B tự host ở mọi khâu", ["server"]),
    ("GitHub Actions → GHCR", ["githubactions"]),
    ("Prometheus + Grafana + Locust khi đo tải", ["prometheus", "grafana"]),
]
x = 30
for s, icos in foot:
    pad = 12 + 18 * len(icos)
    w = len(s) * 6.2 + pad + 12
    rect(x, 700, w, 26, C["line"], C["panel"], rx="13")
    for k, ico in enumerate(icos):
        icon(ico, x + 10 + 18 * k, 706, 14, C["sub"] if ico == "server" else None)
    t(x + pad + 2, 717, s, 11, C["sub"])
    x += w + 10

# ---------------------------------------------------------------- đường chấm đi và thời điểm sáng
path = [
    (115, 128),
    (115, 228),
    (115, 316),
    (250, 316),
    (250, 251),
    (660, 251),
    (660, 208),
    (660, 251),
    (660, 293),
    (375, 293),
    (375, 335),
    (725, 335),
    (725, 377),
    (355, 377),
    (355, 419),
    (735, 419),
    (735, 462),
    (342, 462),
    (342, 480),
]
# Hai chặng gọi mô hình và kho: chấm không đi tới đó, nhưng ô sáng cùng lúc node gọi chúng.
alias: dict[tuple[float, float], tuple[float, float]] = {
    (1000, 161): (405, 251),
    (985, 400): (660, 208),
}
cum = [0.0]
for a, b in zip(path, path[1:], strict=False):
    cum.append(cum[-1] + dist(a, b))
total = cum[-1]


def arrive(p: tuple[float, float]) -> float:
    """Giây trong chu kỳ khi chấm tới điểm p (điểm phải nằm trên đường, lấy lần đầu đi qua)."""
    p = alias.get(p, p)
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
for col in dict.fromkeys(C[k] for k in ("app", "tool", "model", "store", "pipe", "muted")):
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
<desc id="desc">Câu hỏi đi từ giao diện Next.js qua FastAPI vào graph LangGraph 11 node (contextualize, route, plan, agent_retrieve với 8 tool, filter_validity, rerank, grade_context, expand_or_rewrite, generate, verify_citations, self_critique), dùng Qwen3-14B trên vLLM, Qdrant và PostgreSQL; kho dữ liệu dựng từ vbpl.vn bằng pipeline do Airflow điều phối. Sinh bởi docs/img/build_architecture.py.</desc>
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
