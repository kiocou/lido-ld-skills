"""Validation for classroom preview inputs; no files, crypto or device access."""
from collections.abc import Mapping
import math
import re

_NUM = r"\d+(?:\.\d+)?"
_DMS = re.compile(
    rf"(?P<degrees>{_NUM})\s*[°度]\s*"
    rf"(?:(?P<minutes>{_NUM})\s*['′分]\s*"
    rf"(?:(?P<seconds>{_NUM})\s*[\"″秒]\s*)?)?"
)
_HEMI = dict(N=("lat", 1), S=("lat", -1), E=("lon", 1), W=("lon", -1),
             北=("lat", 1), 南=("lat", -1), 东=("lon", 1), 西=("lon", -1))


def finite(value, label):
    try:
        if isinstance(value, bool):
            raise ValueError
        out = float(value)
        if not math.isfinite(out):
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{label}须为有限数字") from None
    return out


def checked_coordinates(lat, lon, label="坐标"):
    lat, lon = finite(lat, f"{label}纬度"), finite(lon, f"{label}经度")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(f"{label}超出范围：纬度须在 ±90° 内，经度须在 ±180° 内")
    return lat, lon


def _coordinate_component(part):
    part = str(part).strip().upper().replace("−", "-")
    axis, hemisphere = _HEMI.get(part[-1:], (None, 1))
    if axis:
        part = part[:-1].strip()
    sign = 1
    if part.startswith(("+", "-")):
        sign = -1 if part[0] == "-" else 1
        if axis and sign != hemisphere:
            raise ValueError("坐标正负号与方向后缀矛盾")
        part = part[1:].strip()
    match = _DMS.fullmatch(part)
    if match:
        d = float(match["degrees"])
        m, s = (float(match[k] or 0) for k in ("minutes", "seconds"))
        if m >= 60 or s >= 60 or (m or s) and not d.is_integer():
            raise ValueError("度分秒格式不正确：分、秒须小于 60")
        value = d + m / 60 + s / 3600
    elif re.fullmatch(_NUM, part):
        value = float(part)
    else:
        raise ValueError("坐标须为十进制度或度分秒，方向可标 N/S/E/W")
    return value * (hemisphere if axis else sign), axis


def parse_latlon(text):
    """Honor explicit directions; unmarked pairs are always latitude, longitude."""
    parts = re.split(r"[,，]", str(text).strip())
    if len(parts) != 2 or any(not p.strip() for p in parts):
        raise ValueError("请输入两个坐标，用逗号分隔")
    (first, axis1), (second, axis2) = map(_coordinate_component, parts)
    if axis1 is not None and axis1 == axis2:
        raise ValueError("坐标必须包含一个纬度和一个经度")
    if axis1 == "lon" or axis2 == "lat":
        first, second = second, first
    return checked_coordinates(first, second, "起飞点 H 的")


def checked_waypoint_index(value, waypoint_count):
    text = str(value).strip()
    if not re.fullmatch(r"[1-9][0-9]*", text):
        raise ValueError("航点编号从 1 开始；H 必须单独设置")
    try:
        index = int(text)
    except ValueError:
        raise ValueError("航点编号过大") from None
    if index > waypoint_count:
        raise ValueError(f"航点 {index} 不存在（共 {waypoint_count} 个）")
    return index


def split_fields(value, smallest, largest, label):
    fields = [v.strip() for v in re.split(r"[,，]", value)]
    if not smallest <= len(fields) <= largest or any(not f for f in fields):
        raise ValueError(f"{label}字段数不对，应为 {smallest}–{largest} 项，用逗号分隔")
    return fields


def validate_spec(spec):
    if not isinstance(spec, Mapping) or not isinstance(spec.get("takeoff"), Mapping):
        raise ValueError("预览数据中缺少独立的 H")
    wps = spec.get("waypoints")
    if not isinstance(wps, list) or not wps:
        raise ValueError("预览数据至少需要一个航点")
    h = spec["takeoff"]
    checked_coordinates(h.get("lat"), h.get("lon"), "起飞点 H 的")
    for key, label in (("height", "高度"), ("horSpeed", "水平速度"), ("verSpeed", "垂直速度")):
        if key in h:
            finite(h[key], f"H {label}")
    for i, wp in enumerate(wps, 1):
        if not isinstance(wp, Mapping):
            raise ValueError(f"航点 {i} 的数据无效")
        checked_coordinates(wp.get("lat"), wp.get("lon"), f"航点 {i} 的")
        for key, label in (("alt", "高度"), ("hspeed", "水平速度"),
                           ("vspeed", "垂直速度"), ("delay", "停留时间")):
            if key in wp:
                finite(wp[key], f"航点 {i} 的{label}")
        for key, label in (("flightYaw", "航线朝向"), ("stopYaw", "停留朝向")):
            if wp.get(key) is not None:
                finite(wp[key], f"航点 {i} 的{label}")
        if wp.get("climb") is not None and wp["climb"] not in ("cooperation", "stop", "协调爬升", "定点爬升"):
            raise ValueError(f"航点 {i} 的爬升方式无效：{wp['climb']}")
    if "closed" in spec and not isinstance(spec["closed"], bool):
        raise ValueError("闭合状态必须为 true 或 false")
    if "over" in spec and spec["over"] not in ("rtl", "loiter", "返航", "就地悬停", "悬停"):
        raise ValueError(f"结束行为无效：{spec['over']}")
    for key, label in (("enter", "起始点"), ("end", "返航点")):
        if key in spec:
            if type(spec[key]) is not int or not (0 <= spec[key] <= len(wps)):
                raise ValueError(f"{label}须为 0..{len(wps)} 的整数")


def validate_point_rows(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("缺少 H，或航点数据结构错误")
    for i, point in enumerate(rows):
        label = "起飞点 H" if i == 0 else f"航点 {i}"
        if not isinstance(point, Mapping):
            raise ValueError(f"{label}的数据结构有误")
        checked_coordinates(point.get("lat"), point.get("lon"), label + "的")
        for key, name in (("height", "高度"), ("horSpeed", "水平速度"), ("verSpeed", "垂直速度")):
            if key in point:
                finite(point[key], f"{label}的{name}")
        if "require" in point:
            if not isinstance(point["require"], Mapping):
                raise ValueError(f"{label}的航点条件无效")
            if "delay" in point["require"]:
                finite(point["require"]["delay"], f"{label}的停留时间")
            for key, name in (("flightYaw", "航线朝向"), ("stopYaw", "停留朝向")):
                if point["require"].get(key) is not None:
                    finite(point["require"][key], f"{label}的{name}")
