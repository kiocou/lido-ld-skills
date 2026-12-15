"""Printable report preview. Draws geometry only; never reads or writes a route file."""
from functools import lru_cache
import math
import os

from PIL import Image, ImageDraw, ImageFont

try:
    from .route_validation import validate_spec
except ImportError:  # direct scripts/ld_route.py entry point
    from route_validation import validate_spec


W, H, SS = 1280, 884, 2
BG = "#EDF3F6"
WHITE, INK, MUTED = "#FFFFFF", "#182E37", "#49636D"
ACCENT, LIGHT = "#086D65", "#EBF6F2"
ORANGE, PALE_ORANGE = "#9D481B", "#FFF0E4"
GRID, EDGE, PLOT = "#E4EDF0", "#DCE8EB", "#F8FBFC"
TURNS = {"cooperation": "协调转弯", "noCooperation": "停止转弯", "loiterCooperation": "定点转弯"}
NUM_COLS = (1072, 1207)


@lru_cache(maxsize=64)
def font(size, weight=False, mono=False):
    windows = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    if mono:
        candidates = [(os.path.join(windows, "consola.ttf"), 0),
                      ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 0),
                      ("/System/Library/Fonts/Menlo.ttc", 0)]
    else:
        candidates = []
    custom = os.environ.get("LD_PREVIEW_FONT")
    if custom:
        candidates.append((custom, 0))
    candidates.extend([
        (os.path.join(windows, "msyhbd.ttc" if weight else "msyh.ttc"), 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-" + ("Bold" if weight else "Regular") + ".ttc", 2),
        ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
        ("/System/Library/Fonts/PingFang.ttc", 0),
        ("/System/Library/Fonts/Supplemental/Songti.ttc", 0),
    ])
    for path, index in candidates:
        try:
            return ImageFont.truetype(path, size * SS, index=index)
        except OSError:
            pass
    raise ValueError("报告预览需要中文字体。请设置 LD_PREVIEW_FONT 或安装 Noto Sans CJK。")


def xy(point):
    return tuple(round(v * SS) for v in point)


class Painter:
    def __init__(self):
        self.image = Image.new("RGB", (W * SS, H * SS), BG)
        self.d = ImageDraw.Draw(self.image)

    def rect(self, box, fill, radius=0, outline=None, width=1):
        self.d.rounded_rectangle(xy(box), radius * SS, fill, outline, width * SS)

    def text(self, x, y, label, size=16, *, fill=INK, bold=False, mono=False, anchor="lt"):
        self.d.text(xy((x, y)), str(label), fill, font(size, bold, mono), anchor=anchor)

    def text_width(self, label, size, bold=False, mono=False):
        return self.d.textlength(str(label), font(size, bold, mono)) / SS

    def crop_text(self, label, width, size, bold=False):
        label = str(label).replace("\n", " ").replace("\r", " ").strip()
        if self.text_width(label, size, bold) <= width:
            return label
        # Bound long pasted titles without splitting CJK words into detached lines.
        lo, hi = 0, len(label)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.text_width(label[:mid] + "…", size, bold) <= width:
                lo = mid
            else:
                hi = mid - 1
        return label[:lo].rstrip() + "…"

    def line(self, points, fill, width=1):
        if len(points) >= 2:
            self.d.line([xy(p) for p in points], fill, width * SS, joint="curve")

    def polygon(self, points, fill):
        self.d.polygon([xy(p) for p in points], fill)

    def dot(self, center, r, fill, outline=None, width=1):
        x, y = center
        self.d.ellipse(xy((x-r, y-r, x+r, y+r)), fill, outline, width*SS)

    def dash(self, p, q, color, width=3, dash=8, gap=5):
        distance = math.dist(p, q)
        if distance < 1e-9:
            return
        dx, dy = ((b-a)/distance for a, b in zip(p, q))
        pos = 0.0
        while pos < distance:
            end = min(pos + dash, distance)
            self.line([(p[0]+dx*pos, p[1]+dy*pos), (p[0]+dx*end, p[1]+dy*end)], color, width)
            pos += dash + gap


def _overlaps(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _inside(box, bounds):
    return all((box[0] >= bounds[0], box[1] >= bounds[1],
                box[2] <= bounds[2], box[3] <= bounds[3]))


def _box(cx, cy, w, h):
    return (cx-w/2, cy-h/2, cx+w/2, cy+h/2)


def _claim(candidates, w, h, busy, bounds):
    for cx, cy in candidates:
        box = _box(cx, cy, w, h)
        guard = (box[0]-4, box[1]-3, box[2]+4, box[3]+3)
        if _inside(guard, bounds) and not any(_overlaps(guard, b) for b in busy):
            busy.append(guard)
            return box
    return None


def _nice_m(px_per_m, low=52, high=135):
    if not math.isfinite(px_per_m) or px_per_m <= 0:
        raise ValueError("无法计算预览比例")
    goal = (low + high) / 2 / px_per_m
    e = math.floor(math.log10(goal))
    candidates = [n * 10.0 ** k for k in range(e-1, e+2) for n in (1, 2, 5)]
    return min((x for x in candidates if low <= x * px_per_m <= high),
               key=lambda x: abs(px_per_m*x-(low+high)/2),
               default=min(candidates, key=lambda x: abs(math.log(x/goal))))


def _direction(e, n):
    return None if math.hypot(e, n) < 0.005 else int(round(math.degrees(math.atan2(e, n)))) % 360


def _metric(n):
    if n >= 1000:
        return f"{n/1000:.2f} km"
    if 0 < n < 1:
        return f"{n:.2f} m"
    return f"{n:.1f} m"


def _segment(start, end):
    dx, dy = end[0]-start[0], end[1]-start[1]
    return math.hypot(dx, dy), _direction(dx, dy)


def _arrow(painter, p, q, color, t=0.67):
    length = math.dist(p, q)
    if length < 58:
        return
    ux, uy = (q[0]-p[0])/length, (q[1]-p[1])/length
    x, y = p[0]+(q[0]-p[0])*t, p[1]+(q[1]-p[1])*t
    painter.polygon([(x+8*ux, y+8*uy), (x-6*ux+6*uy, y-6*uy-6*ux),
                     (x-6*ux-6*uy, y-6*uy+6*ux)], color)



def _line_touches_box(start, end, box):
    # Liang–Barsky clipping. A true result means the line crosses the box.
    x, y = start
    dx, dy = end[0]-x, end[1]-y
    lo, hi = 0.0, 1.0
    for a, b in ((-dx, x-box[0]), (dx, box[2]-x),
                 (-dy, y-box[1]), (dy, box[3]-y)):
        if abs(a) < 1e-12:
            if b < 0:
                return False
            continue
        t = b/a
        if a < 0:
            lo = max(lo, t)
        else:
            hi = min(hi, t)
        if lo > hi:
            return False
    return True

def _label_segment(painter, p, q, distance, bearing, orange, busy, bounds, lines):
    length = math.dist(p, q)
    if length < 52 or bearing is None:
        return False
    ux, uy = (q[0]-p[0])/length, (q[1]-p[1])/length
    label = f"{_metric(distance)}  ·  {bearing:03d}°"
    w = painter.text_width(label, 15, mono=True) + 19
    for t, step in ((t, step) for step in (25, -25, 36, -36, 48, -48, 63, -63, 77, -77)
                    for t in (0.5, 0.42, 0.58, 0.29, 0.71)):
        x, y = p[0]+(q[0]-p[0])*t, p[1]+(q[1]-p[1])*t
        center = (x-uy*step, y+ux*step)
        guard = _box(*center, w+8, 38)
        if any(_line_touches_box(a, b, guard) for a, b in lines):
            continue
        box = _claim([center], w, 30, busy, bounds)
        if box is not None:
            tx = min(max(x, box[0]+7), box[2]-7)
            ty = min(max(y, box[1]+4), box[3]-4)
            painter.line([(x, y), (tx, ty)], "#D9AD91" if orange else "#9FBFBE")
            break
    else:
        return False
    painter.rect(box, PALE_ORANGE if orange else WHITE, 8, "#F0D4C3" if orange else EDGE)
    painter.text((box[0]+box[2])/2, (box[1]+box[3])/2, label, 15,
                 fill=ORANGE if orange else ACCENT, mono=True, anchor="mm")
    return True


def _badge(painter, p, text, origin, busy, bounds):
    x, y = p
    # Try outside the route first; collision checks keep labels legible near H.
    offsets = [(34, -22), (-34, 22), (-34, -22), (34, 22),
               (0, -42), (0, 42), (49, 0), (-49, 0),
               (60, -34), (-60, 34), (-60, -34), (60, 34)]
    color = ORANGE if origin else ACCENT
    w = max(30, painter.text_width(text, 17, bold=True) + 13)
    box = _claim(((x+dx, y+dy) for dx, dy in offsets), w, 28, busy, bounds)
    if not box:
        return False
    cx, cy = (box[0]+box[2])/2, (box[1]+box[3])/2
    ax = min(max(x, box[0]+6), box[2]-6)
    ay = min(max(y, box[1]+5), box[3]-5)
    painter.line([p, (ax, ay)], "#C88969" if origin else "#8AB1AD", 1)
    painter.rect(box, color, 8)
    painter.text(cx, cy, text, 17, fill=WHITE, bold=True, anchor="mm")
    return True


def _draw_compass(p, degrees, wind):
    cx, cy, r = 743, 265, 33
    p.dot((cx, cy), r, WHITE, EDGE)
    angle = math.radians(-degrees)
    target = (cx + 15*math.sin(angle), cy - 15*math.cos(angle))
    p.line([(cx, cy), target], ACCENT, 3)
    p.dot(target, 4, ACCENT)
    p.text(cx+24*math.sin(angle), cy-24*math.cos(angle), "北", 11, fill=INK, bold=True, anchor="mm")
    if wind is not None:
        a = math.radians(wind - degrees)
        p.dash((cx, cy), (cx+19*math.sin(a), cy-19*math.cos(a)), ORANGE, 2, 4, 3)


def _fmt_condition(wps, key, unit, precision=1):
    values = [float(w[key]) for w in wps if w.get(key) is not None]
    if not values:
        return "未设置"
    lo, hi = min(values), max(values)
    fmt = lambda n: f"{n:.{precision}f}".rstrip("0").rstrip(".") if precision else f"{n:.0f}"
    value = fmt(lo) if lo == hi else f"{fmt(lo)}–{fmt(hi)}"
    return value + " " + unit + ("（部分）" if len(values) < len(wps) else "")


def render_report(spec, out, geo, degrees=0.0, wind=None, title=None):
    validate_spec(spec)
    p = Painter()
    wps = spec["waypoints"]
    classroom = spec.get("preview_context") == "local-classroom"
    n = len(wps)
    closed = bool(spec.get("closed", False))
    can_close = closed and n >= 3
    p.text(42, 30, "路线练习  /  GEOMETRY SHEET", 15, fill=ACCENT, bold=True)
    p.text(42, 56, p.crop_text(title or spec.get("title") or "路线几何预览", 940, 40, True),
           40, bold=True)
    subtitle = "先看走向，再核对坐标和题目条件。"
    if classroom:
        subtitle = "课堂平面示意"
        if can_close:
            subtitle += " · 闭合回 1"
        if spec.get("loop") == [0, 1, 1, "all"]:
            subtitle += " · 不循环"
    p.text(44, 111, subtitle, 17, fill=MUTED)
    p.rect((1021, 63, 1238, 111), LIGHT, 15)
    state = "闭合" if can_close else ("不足 3 点" if closed else "开放")
    p.text(1129, 87, f"{n} 个航点 · {state}", 18, fill=ACCENT, bold=True, anchor="mm")

    p.rect((42, 154, 815, 730), WHITE, 22, EDGE)
    p.rect((837, 154, 1238, 730), WHITE, 22, EDGE)
    p.text(64, 175, "航线示意", 23, bold=True)
    p.text(64, 208, "平面等比例 · 方向角从正北顺时针计", 14, fill=MUTED)
    wind_label = f" · 风向 {int(round(wind))%360:03d}°" if wind is not None else ""
    p.text(789, 209, f"画面朝向 {int(round(degrees))%360:03d}°" + wind_label,
           14, fill=MUTED, anchor="rt")
    plot = (62, 235, 794, 663)
    p.rect(plot, PLOT, 15, EDGE)
    geo.k = min(geo.k, 35.0)  # readable scale for coincident / centimetre-scale points
    grid_m = _nice_m(geo.k)
    delta = grid_m*geo.k
    hx, hy = geo.H()
    for vertical, a, begin, end in ((True, hx, plot[0]+9, plot[2]-9),
                                     (False, hy, plot[1]+9, plot[3]-9)):
        q = a + math.ceil((begin-a)/delta)*delta
        while q < end-0.5:
            if vertical:
                p.line([(q, plot[1]+9),(q, plot[3]-9)], GRID)
            else:
                p.line([(plot[0]+9, q),(plot[2]-9, q)], GRID)
            q += delta

    pts = [geo.pt(i) for i in range(n)]
    home = geo.H()
    edges = [(i, i+1) for i in range(n-1)] + ([(n-1, 0)] if can_close else [])
    p.dash(home, pts[0], ORANGE, width=3)
    for a, b in edges:
        p.line([pts[a], pts[b]], WHITE, 8)
        p.line([pts[a], pts[b]], ACCENT, 4)
    for a, b in edges:
        _arrow(p, pts[a], pts[b], ACCENT)
    for point in pts:
        p.dot(point, 5, ACCENT, WHITE, 2)
    p.dot(home, 9, WHITE, ORANGE, 2)
    p.dot(home, 3, ORANGE)
    busy = [_box(*point, 19, 19) for point in pts] + [_box(*home, 24, 24), (704, 235, 785, 304)]
    _badge(p, home, "H", True, busy, plot)
    hidden_nodes = 0
    for i, point in enumerate(pts, 1):
        if n > 16 and i > 12 and i % max(2, math.ceil(n/10)) != 0 and i != n:
            hidden_nodes += 1
        elif not _badge(p, point, str(i), False, busy, plot):
            hidden_nodes += 1
    home_leg = _segment((0, 0), geo.en[0])
    lines = [(home, pts[0])] + [(pts[a], pts[b]) for a, b in edges]
    _label_segment(p, home, pts[0], *home_leg, True, busy, plot, lines)
    hidden_edge = 0
    for a, b in edges:
        if len(edges) > 14 or not _label_segment(p, pts[a], pts[b], *_segment(geo.en[a], geo.en[b]), False, busy, plot, lines):
            hidden_edge += 1
    _draw_compass(p, degrees, wind)

    # A real scale bar: do not clamp pixels after choosing its label.
    start, sy = 69, 690
    p.line([(start, sy), (start+delta, sy)], INK, 2)
    for cx in (start, start+delta):
        p.line([(cx, sy-4),(cx, sy+4)], INK, 2)
    p.text(start+delta/2, 705, f"{grid_m:g} m", 13, fill=MUTED, mono=True, anchor="mt")
    p.dash((270, 692), (311, 692), ORANGE, width=3)
    p.text(321, 684, "H 示意至 1" if classroom else "H 起飞点至 1", 15, fill=ORANGE)
    p.line([(505, 692), (552, 692)], ACCENT, 4)
    p.text(564, 684, "航点连线与方向", 15, fill=ACCENT)
    if hidden_nodes or hidden_edge:
        p.text(787, 708, "图中标注避让，数值见右表", 11, fill=MUTED, anchor="rt")

    p.text(860, 175, "坐标核对", 24, bold=True)
    p.text(860, 210, "以 H 为原点 · X 向东，Y 向北", 15, fill=MUTED)
    p.rect((858, 240, 1217, 272), PLOT, 7)
    p.text(871, 248, "点位", 14, bold=True)
    for x, label in zip(NUM_COLS, ("X 东 / m", "Y 北 / m")):
        p.text(x, 248, label, 14, bold=True, anchor="rt")
    rows = [("H", 0.0, 0.0)] + [(str(i), e, north) for i, (e, north) in enumerate(geo.en, 1)]
    visible_rows = rows[:11] if classroom else rows[:7]
    row_step = 21 if classroom else 30
    y_pad = 3 if classroom else 6
    for i, (name, e, north) in enumerate(visible_rows):
        y = 275+i*row_step
        tint = PALE_ORANGE if name == "H" else (PLOT if i % 2 == 0 else WHITE)
        p.rect((858, y, 1217, y+row_step-2), tint, 6)
        p.text(871, y+y_pad, name, 15 if classroom else 16, fill=ORANGE if name == "H" else INK, bold=True)
        for x, val in zip(NUM_COLS, (e, north)):
            # Avoid displaying signed zero after rounding.
            p.text(x, y+y_pad, f"{(0 if abs(val) < 0.00005 else val):.4f}", 15 if classroom else 16,
                   fill=ORANGE if name == "H" else INK, mono=True, anchor="rt")
    y = 279+len(visible_rows)*row_step
    if len(rows) > len(visible_rows):
        p.text(871, y+2, f"其余 {len(rows)-len(visible_rows)} 个点未列，路线仍全绘。", 12, fill=MUTED)
        y += 22
    y = max(y+7, 416)
    p.line([(858, y), (1217, y)], EDGE)
    if classroom:
        p.text(860, y+18, "H · 课堂平面原点", 16, bold=True)
        label = spec.get("classroom_origin_label") or "地点示意，不是地理起飞坐标"
        p.text(860, y+45, p.crop_text(label, 355, 14), 14, fill=MUTED)
    else:
        p.text(860, y+18, "H 的经纬度", 16, bold=True)
        home_data = spec["takeoff"]
        p.text(860, y+45, f"经度 {float(home_data['lon']):.6f}°", 14, fill=MUTED)
        p.text(1217, y+45, f"纬度 {float(home_data['lat']):.6f}°", 14, fill=MUTED, anchor="rt")

    p.text(860, y+80, "分段核对", 17, bold=True)
    p.text(1096, y+82, "距离", 13, fill=MUTED, anchor="rt")
    p.text(1217, y+82, "方位角", 13, fill=MUTED, anchor="rt")
    segments = [("H → 1", *home_leg)]
    segments += [(f"{a+1} → {b+1}", *_segment(geo.en[a], geo.en[b])) for a, b in edges]
    n_segments = 4 if len(rows) <= 5 else 2
    for i, (label, length, bearing) in enumerate(segments[:n_segments]):
        sy = y+107+i*24
        color = ORANGE if i == 0 else ACCENT
        p.text(860, sy, label, 15, fill=color, bold=True)
        p.text(1096, sy, _metric(length), 14, fill=color, mono=True, anchor="rt")
        p.text(1217, sy, "同点" if bearing is None else f"{bearing:03d}°",
               14, fill=color, mono=bearing is not None, anchor="rt")
    foot_y = y+116+min(len(segments), n_segments)*24
    if edges:
        total = math.fsum(distance for _, distance, _ in segments[1:])
        p.text(860, foot_y, "航线合计（不含 H → 1）", 13, fill=MUTED)
        p.text(1217, foot_y, _metric(total), 14, mono=True, anchor="rt")
    if len(segments) > n_segments:
        p.text(860, foot_y+22, f"其余 {len(segments)-n_segments} 段未在表中展开", 11, fill=MUTED)

    p.rect((42, 751, 1238, 835), WHITE, 18, EDGE)
    p.text(66, 773, "题目条件", 18, bold=True)
    p.text(66, 801, "按航点归纳", 13, fill=MUTED)
    turns = {TURNS.get(w.get("turn"), w.get("turn")) for w in wps}
    turn = (str(next(iter(turns)) or "未设置") if len(turns) == 1 else "逐点不同")
    values = [("高度", _fmt_condition(wps, "alt", "m")),
              ("水平速度", _fmt_condition(wps, "hspeed", "m/s")),
              ("垂直速度", _fmt_condition(wps, "vspeed", "m/s")),
              ("停留时间", _fmt_condition(wps, "delay", "s")),
              ("转弯方式", turn)]
    for i, (label, value) in enumerate(values):
        x = 249 + i*195
        p.line([(x-17, 771), (x-17, 816)], EDGE)
        p.text(x, 773, label, 14, fill=MUTED)
        p.text(x, 798, p.crop_text(value, 158, 17, True), 17, bold=True)
    footer = "仅供课堂预览 · 无真实起飞坐标 · 不生成原生飞行文件" if classroom else "仅作题目几何核对，不含底图或飞行条件验证。"
    p.text(43, 856, footer, 13, fill=MUTED)
    p.text(1238, 856, "H 不计入航点数", 13, fill=MUTED, anchor="rt")
    resampling = getattr(Image, "Resampling", Image)
    p.image.resize((W, H), resampling.LANCZOS).save(out, "PNG", optimize=True)
