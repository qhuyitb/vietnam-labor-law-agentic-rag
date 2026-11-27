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
W, H = 1430, 880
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
    """Dây nhiều đoạn, góc bo.

    kind: flow / slow là nét liền mảnh có hạt sáng chạy dọc (nhanh / chậm); dash là nét đứt
    đứng yên cho triển khai và quan sát. arrow: end, both hoặc none.
    """
    d = rounded(pts)
    mid = color.lstrip("#")
    m = ""
    if arrow in ("end", "both"):
        m += f' marker-end="url(#m{mid})"'
    if arrow == "both":
        m += f' marker-start="url(#s{mid})"'
    if kind == "dash":
        out.append(
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.2" '
            f'stroke-dasharray="4 4" stroke-opacity="0.8"{m}/>'
        )
        return
    out.append(
        f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.4" stroke-opacity="0.75"{m}/>'
    )
    cls = "flow slow" if kind == "slow" else "flow"
    out.append(
        f'<path class="{cls}" d="{d}" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round"/>'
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
    "Vòng đời một câu hỏi: Agent tự chọn tool, các node bắt buộc lọc hiệu lực, chấm ngữ cảnh và kiểm trích dẫn.",
    12,
    C["sub"],
)
lx = 1025
for i, (name, col) in enumerate(
    [("node gọi LLM", C["llm"]), ("node kiểm soát", C["guard"]), ("tool", C["tool"])]
):
    x = lx + i * 128
    out.append(f'<rect x="{x}" y="30" width="10" height="10" rx="2" fill="{col}"/>')
    t(x + 16, 39, name, 11, C["sub"])
for i, (name, col, dash) in enumerate(
    [
        ("luồng câu hỏi", C["app"], ""),
        ("dữ liệu", C["store"], ""),
        ("triển khai, quan sát", C["muted"], "4 5"),
    ]
):
    x = lx + i * 128
    out.append(
        f'<line x1="{x}" y1="57" x2="{x + 12}" y2="57" stroke="{col}" stroke-width="2" stroke-dasharray="{dash}"/>'
    )
    t(x + 18, 61, name, 11, C["sub"])

# ---------------------------------------------------------------- khung Docker Compose (máy cá nhân)
rect(
    180,
    84,
    925,
    646,
    "#2496ed",
    "#0d1526",
    rx="16",
    extra='stroke-opacity="0.5" stroke-dasharray="6 5"',
)
icon("docker", 196, 92, 16)
t(218, 105, "DOCKER COMPOSE", 11, "#2496ed", weight="700")
t(330, 105, "máy cá nhân · API stateless, state bền ở PostgreSQL", 11, C["sub"])

# ---------------------------------------------------------------- người dùng và cột ứng dụng
card(20, 124, 140, 56, "Người dùng", ["hỏi bằng tiếng Việt"], C["app"], "user", at=(90, 144))
icon("cloudflare", 22, 190, 15)
t(42, 202, "Cloudflare Tunnel", 10, C["sub"])
card(200, 124, 180, 56, "Next.js", ["chat · trang quản trị"], C["app"], "nextdotjs", at=(275, 144))
card(
    200,
    232,
    180,
    64,
    "FastAPI",
    ["stateless · SSE /stream", "embed câu hỏi BGE-M3 (CPU)"],
    C["app"],
    "fastapi",
    at=(275, 244),
)
card(200, 352, 180, 56, "Redis", ["cache truy xuất · rate limit"], C["muted"], "redis")
card(
    200,
    444,
    180,
    66,
    "Giám sát",
    ["Prometheus · Grafana", "Locust khi đo tải"],
    C["muted"],
    "prometheus",
)

edge([(160, 144), (200, 144)], C["app"])
edge([(200, 162), (160, 162)], C["app"], "slow")
edge([(275, 180), (275, 232)], C["app"])
edge([(305, 232), (305, 180)], C["app"], "slow")
label(315, 210, "SSE từng bước", anchor="start")
edge([(290, 296), (290, 352)], C["muted"], "dash", "none")
edge([(200, 270), (190, 270), (190, 477), (200, 477)], C["muted"], "dash", "none")

# ---------------------------------------------------------------- khung Agent
rect(410, 120, 680, 492, C["line"], C["panel"], rx="14")
t(430, 144, "AGENT", 11, C["llm"], weight="700")
t(
    480,
    144,
    "LangGraph StateGraph · lõi ReAct · 11 node · chạy trong tiến trình FastAPI",
    11,
    C["sub"],
)

# khay 8 tool
rect(430, 156, 640, 92, C["tool"], "#16182a", extra='stroke-opacity="0.45" stroke-dasharray="3 4"')
t(442, 172, "8 TOOL · Agent tự chọn gọi, tối đa 12 lượt mỗi câu hỏi", 10, C["tool"], weight="600")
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
    x, y = 442 + (i % 4) * 156, 180 + (i // 4) * 32
    if i == 0:
        glow(x, y, 148, 26, C["tool"], (800, 248), rx=6)
    rect(x, y, 148, 26, C["tool"], "#1b1a1f", rx="6", extra='stroke-opacity="0.55"')
    t(x + 74, y + 17, name, 11, "#fde68a", anchor="middle", mono="1")

# các node
node(
    430, 298, 230, 46, "contextualize · route · plan", "gộp 1 lượt gọi LLM", C["llm"], at=(545, 321)
)
node(700, 298, 200, 46, "agent_retrieve", "ReAct · ≤4 lượt tool / vòng", C["llm"], at=(800, 321))
node(930, 298, 140, 46, "expand_or_rewrite", "≤3 vòng ngoài", C["llm"])
node(430, 382, 170, 46, "filter_validity", "hiệu lực 2 cấp · as_of", C["guard"], at=(515, 405))
node(630, 382, 120, 46, "rerank", "bge-reranker-v2-m3", C["guard"], at=(690, 405))
node(780, 382, 170, 46, "grade_context", "3 mức kiểu CRAG", C["guard"], at=(800, 405))
node(430, 466, 130, 46, "generate", "trích dẫn từng ý", C["llm"], at=(495, 489))
node(590, 466, 180, 46, "verify_citations", "tất định, không dùng LLM", C["guard"], at=(680, 489))
node(800, 466, 120, 46, "self_critique", "kiểu Self-RAG", C["guard"], at=(860, 489))

# outcome
outs = [
    ("answered", C["guard"], 105),
    ("refused", C["muted"], 95),
    ("clarify · HITL", C["tool"], 115),
    ("no_basis", C["rose"], 100),
]
x = 430
for i, (name, col, w) in enumerate(outs):
    if i == 0:
        glow(x, 566, w, 28, col, (482, 566), rx=14)
    rect(x, 566, w, 28, col, C["card"], rx="14", extra='stroke-opacity="0.8"')
    t(x + w / 2, 584, name, 11, C["text"], anchor="middle", mono="1")
    x += w + 10
t(885, 578, "no_basis → hàng đợi leo thang,", 10, C["sub"])
t(885, 592, "admin xem lại", 10, C["sub"])

# dây trong khung Agent
edge([(660, 321), (700, 321)], C["app"])
edge([(800, 298), (800, 248)], C["tool"], "flow", "both")
edge([(800, 344), (800, 363), (515, 363), (515, 382)], C["app"])
edge([(600, 405), (630, 405)], C["app"])
edge([(750, 405), (780, 405)], C["app"])
# grade_context: 3 mức, 4 đường ra
edge([(800, 428), (800, 447), (495, 447), (495, 466)], C["app"])
label(650, 451, "đủ căn cứ", C["guard"], bg=C["panel"])
edge([(950, 405), (1000, 405), (1000, 344)], C["tool"], "slow")
label(995, 372, "chưa đủ, còn vòng", C["tool"], anchor="end", bg=C["panel"])
edge([(930, 321), (900, 321)], C["tool"], "slow")
edge([(940, 428), (940, 548), (707, 548), (707, 566)], C["tool"], "slow")
edge([(940, 548), (825, 548), (825, 566)], C["rose"], "slow")
label(948, 490, "hết vòng", C["sub"], anchor="start", bg=C["panel"])
label(766, 552, "mơ hồ", C["tool"], bg=C["panel"])
label(882, 552, "không dùng được", C["rose"], bg=C["panel"])
edge([(560, 489), (590, 489)], C["app"])
edge([(770, 489), (800, 489)], C["app"])
edge([(860, 512), (860, 526), (482, 526), (482, 566)], C["app"])

# vào và ra khỏi graph
edge([(380, 262), (470, 262), (470, 298)], C["app"])
edge([(430, 580), (395, 580), (395, 284), (380, 284)], C["app"], "slow")
label(395, 440, "stream", C["app"])

# ---------------------------------------------------------------- kho dữ liệu (trong Docker Compose)
card(780, 650, 140, 64, "Qdrant", ["dense + sparse"], C["store"], "qdrant", at=(800, 248))
card(950, 650, 140, 64, "PostgreSQL", ["văn bản · hiệu lực"], C["store"], "postgresql")
edge([(850, 612), (850, 650)], C["store"])
label(850, 634, "hybrid", C["store"])
edge([(1020, 612), (1020, 650)], C["store"])
label(1020, 634, "tra cứu", C["store"])

# ---------------------------------------------------------------- bên ngoài: GPU, Langfuse, CI/CD
rect(1150, 120, 260, 160, C["model"], C["card"], extra='stroke-opacity="0.75"')
icon("nvidia", 1164, 130, 18)
t(1188, 144, "GPU thuê theo buổi", 14, C["text"], weight="600")
t(1166, 161, "1 card 24GB · dùng xong terminate", 10, C["sub"])
glow(1165, 172, 230, 42, C["model"], (545, 321))
rect(1165, 172, 230, 42, C["model"], "#1a1430", rx="8", extra='stroke-opacity="0.6"')
t(1177, 189, "vLLM · Qwen3-14B AWQ", 12, C["text"], weight="600", mono="1")
t(1177, 205, "tool calling · JSON schema · 16k", 10, C["sub"])
rect(1165, 222, 230, 40, C["model"], "#1a1430", rx="8", extra='stroke-opacity="0.6"')
t(1177, 247, "TEI · bge-reranker-v2-m3", 12, C["text"], weight="600", mono="1")
edge([(1090, 193), (1165, 193)], C["model"])
label(1127, 186, "LLM", C["model"])
edge([(1090, 242), (1165, 242)], C["model"])
label(1127, 235, "rerank", C["model"])

card(
    1150, 304, 260, 56, "Langfuse Cloud", ["trace từng node, từng lượt tool"], C["sub"], "activity"
)
edge([(1090, 332), (1150, 332)], C["muted"], "dash")

card(
    1150, 400, 260, 56, "GitHub Actions", ["lint · test · build image"], C["muted"], "githubactions"
)
card(1150, 496, 260, 56, "GHCR", ["image api và web"], C["muted"], "github")
edge([(1280, 456), (1280, 496)], C["muted"], "dash")
label(1288, 480, "push", anchor="start")
edge([(1150, 524), (1105, 524)], C["muted"], "dash")
label(1127, 517, "pull")

# ---------------------------------------------------------------- pipeline dữ liệu
rect(20, 750, 1390, 108, C["line"], C["panel"], rx="14")
icon("apacheairflow", 36, 761, 17)
t(60, 774, "PIPELINE DỮ LIỆU", 11, C["pipe"], weight="700")
t(
    172,
    774,
    "Airflow điều phối, mỗi task gọi một lệnh make · ~2.150 văn bản, ~32.700 chunk (1 Điều, tách Khoản khi dài)",
    11,
    C["sub"],
)
steps = [
    ("vbpl.vn", "gateway JSON", 38, 125),
    ("discover", "lần theo quan hệ", 220, 100),
    ("crawl", "resume được", 377, 90),
    ("data/raw", "không bao giờ xóa", 524, 105),
    ("process", "clean · parse · chunk", 686, 165),
    ("knowledge", "hiệu lực · thuật ngữ", 908, 135),
    ("index", "BGE-M3 · GPU", 1100, 120),
    ("load-db", "18 bảng", 1277, 110),
]
for i, (name, sub, x, w) in enumerate(steps):
    node(x, 792, w, 46, name, sub, C["pipe"])
    if i:
        px, pw = steps[i - 1][2], steps[i - 1][3]
        edge([(px + pw, 815), (x, 815)], C["pipe"], "slow")
edge([(1160, 792), (1160, 742), (850, 742), (850, 714)], C["pipe"], "slow")
edge([(1332, 792), (1332, 734), (1020, 734), (1020, 714)], C["pipe"], "slow")

# ---------------------------------------------------------------- đường chấm đi và thời điểm sáng
# Vòng đời một câu hỏi: người dùng → API → graph → answered → stream ngược về người dùng.
path = [
    (90, 144),
    (275, 144),
    (275, 262),
    (470, 262),
    (470, 321),
    (800, 321),
    (800, 248),
    (800, 321),
    (800, 363),
    (515, 363),
    (515, 405),
    (800, 405),
    (800, 447),
    (495, 447),
    (495, 489),
    (860, 489),
    (860, 526),
    (482, 526),
    (482, 580),
    (395, 580),
    (395, 284),
    (305, 284),
    (305, 162),
    (90, 162),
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
    # Mũi tên kích thước cố định 8px (userSpaceOnUse), không phóng theo độ dày nét.
    common = 'viewBox="0 0 10 10" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse"'
    markers.append(
        f'<marker id="m{mid}" {common} refX="9" refY="5" orient="auto">'
        f'<path d="M0,1 L10,5 L0,9 L2.5,5 z" fill="{col}"/></marker>'
        f'<marker id="s{mid}" {common} refX="1" refY="5" orient="auto">'
        f'<path d="M10,1 L0,5 L10,9 L7.5,5 z" fill="{col}"/></marker>'
    )

style = f"""
.flow {{ stroke-dasharray: 0.1 13; opacity: 0.9; animation: dash 1.1s linear infinite; }}
.slow {{ animation-duration: 2.2s; }}
@keyframes dash {{ to {{ stroke-dashoffset: -13.1; }} }}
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
