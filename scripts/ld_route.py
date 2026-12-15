#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ld_route.py — 离线生成/编辑凌动地面站 .ld 航线（AES-256-SIC）.
流程: plan(预览PNG+spec) -> 用户确认 -> make(.ld) | edit | decode | verify
"""
import argparse, base64, json, math, os, random, sys, copy
from pathlib import Path

KEY = b"77303d5fb280709fcbb7a0790e1bf54d"
HERE = Path(__file__).resolve().parent
TPL_DIR = HERE.parent / "templates"
sys.path.insert(0, str(HERE))
from route_validation import (checked_coordinates, checked_waypoint_index, finite,
                              parse_latlon, split_fields, validate_point_rows, validate_spec)
from preview_outputs import PreviewOutputError, publish_preview_pair
from route_sequence import (LOOP_INFINITE, NO_REPEAT, route_order, check_observed_import_loss,
                            validate_enter_end_over, validate_loop)
from fixed_stop_template import write_fixed_stop_template
try:
    import preview_styles as PV
except Exception:
    PV = None

# ---------- crypto / container ----------
def _aes():
    from Crypto.Cipher import AES
    return AES
def decrypt_ld(path):
    s = Path(path).read_bytes().decode("ascii", "ignore")
    b = s[4:]; i = b.find("==")
    iv = base64.b64decode(b[:i+2]); ct = base64.b64decode(b[i+2:])
    pt = _aes().new(KEY, 6, nonce=b"", initial_value=iv).decrypt(ct)  # 6 = CTR/SIC
    q = pt[-1]; return json.loads(pt[:-q].decode("utf-8"))
def encrypt_ld(obj, path, iv=None):
    iv = iv or os.urandom(16)
    raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    q = 16 - len(raw) % 16; raw += bytes([q]) * q
    ct = _aes().new(KEY, 6, nonce=b"", initial_value=iv).encrypt(raw)
    Path(path).write_text("0024" + base64.b64encode(iv).decode() + base64.b64encode(ct).decode(), "ascii")
    return path

# ---------- geometry ----------
_A = 6378137.0; _F = 1/298.257223563; _E2 = _F * (2 - _F)
def _ecef(lat, lon):
    la, lo = math.radians(lat), math.radians(lon)
    n = _A / math.sqrt(1 - _E2 * math.sin(la)**2)
    return (n*math.cos(la)*math.cos(lo), n*math.cos(la)*math.sin(lo), n*(1-_E2)*math.sin(la))
def enu(lat, lon, olat, olon):
    x, y, z = _ecef(lat, lon); x0, y0, z0 = _ecef(olat, olon)
    dx, dy, dz = x-x0, y-y0, z-z0
    la, lo = math.radians(olat), math.radians(olon)
    return (-math.sin(lo)*dx + math.cos(lo)*dy,
            -math.sin(la)*math.cos(lo)*dx - math.sin(la)*math.sin(lo)*dy + math.cos(la)*dz)
def to_latlon(olat, olon, e, n):
    lat = olat + n / 111132.0
    return lat, olon + e / (111320.0 * math.cos(math.radians(olat)))

# ---------- mission ----------
def _nav(lat, lon, z):
    return {"param1":0.0,"param2":0.0,"param3":0.0,"param4":0.0,"x":int(lat*1e7),"y":int(lon*1e7),"z":float(z),"mavCmd":16,"frame":3}
def _climb_stop(z):
    return {"param1":0.0,"param2":0.0,"param3":0.0,"param4":0.0,"x":0,"y":0,"z":float(z),"mavCmd":16,"frame":3}
def _spd(h, v):
    # Native LingDongGS always writes param3=-2.0 (throttle sentinel), not -verSpeed
    return [{"param1":float(i),"param2":float(h if i==1 else v),"param3":-2.0,"param4":0.0,"x":0,"y":0,"z":0.0,"mavCmd":178,"frame":3} for i in (1,2,3)]
def _hold93(sec):
    return {"param1":float(sec),"param2":0.0,"param3":0.0,"param4":0.0,"x":0,"y":0,"z":0.0,"mavCmd":93,"frame":3}
def _turn178(kind):
    p1={"loiterCooperation":0.0,"noCooperation":1.0,"adjustCooperation":2.0}.get(kind)
    if p1 is None: return None
    return {"param1":p1,"param2":-1.0,"param3":-1.0,"param4":0.0,"x":0,"y":0,"z":0.0,"mavCmd":178,"frame":3}
def _yaw115(angle, speed):
    return {"param1":float(angle),"param2":float(speed),"param3":0.0,"param4":0.0,"x":0,"y":0,"z":0.0,"mavCmd":115,"frame":3}
def _jump177(target_idx, count):
    return {"param1":float(target_idx),"param2":float(count),"param3":0.0,"param4":0.0,"x":0,"y":0,"z":0.0,"mavCmd":177,"frame":3}
def _zero16():
    return {"param1":0.0,"param2":0.0,"param3":0.0,"param4":0.0,"x":0,"y":0,"z":0.0,"mavCmd":16,"frame":3}
def _land21(lat, lon, z):
    return {"param1":0.0,"param2":0.0,"param3":0.0,"param4":0.0,"x":int(lat*1e7),"y":int(lon*1e7),"z":float(z),"mavCmd":21,"frame":3}
def _delay112(sec):
    return {"param1":float(sec),"param2":0.0,"param3":0.0,"param4":0.0,"x":0,"y":0,"z":0.0,"mavCmd":112,"frame":3}
def _loiter19(lat, lon, z=0.0):
    return {"param1":600.0,"param2":0.0,"param3":0.0,"param4":0.0,"x":int(lat*1e7),"y":int(lon*1e7),"z":float(z),"mavCmd":19,"frame":3}
RTL = {"param1":0.0,"param2":0.0,"param3":0.0,"param4":0.0,"x":225117033,"y":1134426712,"z":0.0,"mavCmd":20,"frame":3}
def _emit_wp(w):
    req = w.get("require") or {}
    out = _spd(w.get("horSpeed", 4), w.get("verSpeed", 2))
    if req.get("climb") == "stop":
        out.append(_climb_stop(w.get("height", 30)))
    if req.get("flightYaw") is not None:
        out.append(_yaw115(req["flightYaw"], 60.0))
    tm = _turn178(req.get("turn"))
    if tm:
        out.append(tm)
    out.append(_nav(w["lat"], w["lon"], w.get("height", 30)))
    stop_yaw = req.get("stopYaw")
    if stop_yaw is not None:
        out.append(_yaw115(stop_yaw, 65.0))
    try: delay = float(req.get("delay", 0) or 0)
    except Exception: delay = 0.0
    if stop_yaw is not None:
        # Native LingDongGS adds a 3.0s rotation buffer to cmd=93 whenever stopYaw is specified
        out.append(_hold93(delay + 3.0))
    elif delay > 0:
        out.append(_hold93(delay))
    return out
def rebuild(obj):
    rs = obj["routeDesign"]; pts = rs["points"]
    n_wps = len(pts) - 1
    closed = rs.get("closed", False)
    loop_raw = rs.get("loop", NO_REPEAT)
    _, origin_idx = route_order(len(pts), closed, loop_raw)
    loop_cnt, loop_start, loop_end, loop_mode = validate_loop(loop_raw, n_wps)
    enter, end, over = validate_enter_end_over(
        rs.get("enter", 1), rs.get("end", 0), rs.get("over", "rtl"), n_wps
    )
    h = pts[0]
    origin = pts[origin_idx]
    items = [_nav(h["lat"], h["lon"], h.get("height", 50))]
    has_enter_jump = (enter != 1 and n_wps >= 1)
    if has_enter_jump:
        items.append(None)
    wp_start_idx = {}
    for i in range(1, len(pts)):
        wp_start_idx[i] = len(items)
        items += _emit_wp(pts[i])
        if loop_cnt > 0:
            actual_start = 1 if loop_mode == "all" else loop_start
            actual_end = n_wps if loop_mode == "all" else loop_end
            if i == actual_end:
                items.append(_jump177(wp_start_idx[actual_start], loop_cnt))
                items.append(_zero16())
    if has_enter_jump:
        items[1] = _jump177(wp_start_idx[enter if enter > 0 else 1], 1)
    if closed and n_wps >= 1:
        items += _emit_wp(pts[1])
    if over == "loiter":
        items.append(_loiter19(h["lat"], h["lon"], h.get("height", 0.0)))
    elif end > 0:
        ep = pts[end]
        items += _spd(ep.get("horSpeed", 4), ep.get("verSpeed", 2))
        items.append(_land21(ep["lat"], ep["lon"], ep.get("height", 30)))
        items.append(_delay112(round(end * 0.01, 4)))
    else:
        items.append(copy.deepcopy(RTL))
    obj["missionItems"] = items; rs["missionSequence"] = items
    rs["geometry"] = {
        "frame": {"model": "WGS84-ENU-ellipsoid-surface", "version": 1,
                  "origin": {"latitude": origin["lat"], "longitude": origin["lon"]}},
        "coordinates": [{"id": w["id"], "geographic": {"latitude": w["lat"], "longitude": w["lon"]},
                         "planar": list(enu(w["lat"], w["lon"], origin["lat"], origin["lon"])),
                         "source": "geographic"} for w in pts[1:]],
    }
    for k, v in (("version",1),("takeoff",None),("landing",None),("closed",False),("enter",1),("end",0),("over","rtl"),("loop",list(NO_REPEAT))):
        rs.setdefault(k, v)
    obj.setdefault("cTakeOffHeight", 10.0)
    return obj

def summary(obj):
    route = obj.get("routeDesign") if isinstance(obj, dict) else None
    if not isinstance(route, dict) or not isinstance(obj.get("missionItems"), list):
        raise ValueError("文件缺少有效的路线数据或任务清单")
    pts = route.get("points")
    validate_point_rows(pts)
    h = pts[0]
    return {"takeoff":[h.get(k) for k in ("lat", "lon", "height", "horSpeed", "verSpeed")],
            "waypoints":len(pts)-1, "missionItems":len(obj["missionItems"]),
            "closed":bool(route.get("closed")), "loop":route.get("loop", [0, 1, 1, "all"]),
            "enter":route.get("enter", 1), "end":route.get("end", 0), "over":route.get("over", "rtl"),
            "ground_station_import_tested":False}

# ---------- shapes ----------
def shape_enu(shape, size, n):
    if shape == "heart":
        return [(16*math.sin(t)**3*size, (13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t))*size)
                for t in (2*math.pi*i/n for i in range(n))]
    if shape == "circle":
        return [(size*math.cos(2*math.pi*i/n), size*math.sin(2*math.pi*i/n)) for i in range(n)]
    if shape == "square": return [(size,size),(-size,size),(-size,-size),(size,-size)][:n]
    if shape == "triangle": return [(size*math.cos(a), size*math.sin(a)) for a in (math.pi/2, math.pi/2+2*math.pi/3, math.pi/2+4*math.pi/3)]
    if shape == "star":
        if n < 6 or n % 2:
            raise ValueError("星形顶点必须是至少 6 的偶数，尖点与凹点交替")
        points = []
        for i in range(n):
            angle = math.pi / 2 + i * math.tau / n
            radius = size if i % 2 == 0 else size * 0.38
            points.append((radius * math.cos(angle), radius * math.sin(angle)))
        return points
    if shape == "line": return [(-size,0.0),(size,0.0)]
    raise SystemExit("unknown shape: "+shape)


# ---------- preview ----------
def render_png(spec, path, style="paper", compass="N", wind=None, title=None):
    if PV is None:
        raise SystemExit("缺 preview_styles.py")
    return PV.render(spec, path, style, compass, wind, title)

# ---------- CLI ----------
def main():
    ap = argparse.ArgumentParser(prog="ld_route")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("doctor")
    sp.add_parser("templates")
    sp.add_parser("styles")
    p = sp.add_parser("plan")
    for k in ("--template","--shape"): p.add_argument(k)
    for k in ("--lat","--lon","--size","--n","--alt","--hspeed","--vspeed","--h-below","--h-lat","--h-lon","--h-height","--h-hspeed","--h-vspeed","--takeoff-height"):
        p.add_argument(k, type=int if k == "--n" else float)
    p.add_argument("--closed", choices=["true","false"]); p.add_argument("--spec", required=True); p.add_argument("--preview", required=True)
    p.add_argument("--style", default="report"); p.add_argument("--compass", default="N"); p.add_argument("--wind"); p.add_argument("--title")
    p.add_argument("--heading", type=float); p.add_argument("--heading-edge", default="1-2"); p.add_argument("--h-rel")
    p.add_argument("--h-dms", help="带 N/S/E/W 的经纬度可用任意顺序；无方向后缀时按纬度、经度")
    p.add_argument("--delay", type=float); p.add_argument("--turn"); p.add_argument("--alts"); p.add_argument("--max-points", type=int, default=64)
    p.add_argument("--climb"); p.add_argument("--flight-yaw", type=float); p.add_argument("--stop-yaw", type=float)
    p.add_argument("--loop", help="循环：0/不循环 | 次数(如 2) | 无限/infinite | 次数,起点,终点(部分循环)")
    p.add_argument("--over", help="结束行为：rtl/返航 或 loiter/就地悬停")
    p.add_argument("--enter", type=int, help="起始点编号（0=起飞点，1..N=航点）")
    p.add_argument("--end", type=int, help="返航点编号（0=起飞点，1..N=航点）")
    m = sp.add_parser("make"); m.add_argument("spec"); m.add_argument("out"); m.add_argument("--preview")
    m.add_argument("--style", default="report"); m.add_argument("--compass", default="N"); m.add_argument("--wind"); m.add_argument("--title")
    e = sp.add_parser("encode"); e.add_argument("json"); e.add_argument("out")
    d = sp.add_parser("decode"); d.add_argument("ld"); d.add_argument("--out")
    v = sp.add_parser(
        "verify", help="检查本地路线数据，不代表通过凌动导入验证",
        description="只检查文件自身的路线结构及坐标，不启动凌动，不验证题意或可飞行性。"
    )
    v.add_argument("ld")
    fixed = sp.add_parser("fixed-stop", help="沿用符合已验证结构的原版三点闭合样本，只改固定停留")
    fixed.add_argument("original_ld")
    fixed.add_argument("out_ld")
    fixed.add_argument("--seconds", required=True, type=int, choices=(1, 2, 3, 4, 5))
    ed = sp.add_parser("edit"); ed.add_argument("in_ld"); ed.add_argument("out_ld")
    ed.add_argument("--takeoff"); ed.add_argument("--set-point", action="append", default=[])
    ed.add_argument("--alt-all", type=float); ed.add_argument("--hspeed-all", type=float); ed.add_argument("--vspeed-all", type=float)
    ed.add_argument("--turn-all"); ed.add_argument("--delay-all", type=float); ed.add_argument("--climb-all")
    ed.add_argument("--flight-yaw-all", help="全部航点航线朝向角度，或 none/不指定 清除")
    ed.add_argument("--stop-yaw-all", help="全部航点停留朝向角度，或 none/不指定 清除")
    ed.add_argument("--loop", help="循环：0/不循环 | 次数 | 无限/infinite | 次数,起点,终点")
    ed.add_argument("--over"); ed.add_argument("--enter", type=int); ed.add_argument("--end", type=int)
    ed.add_argument("--closed", choices=["true","false"])
    a = ap.parse_args()
    if a.cmd == "doctor":
        import importlib
        ok = True
        for mod in ("Crypto","PIL"):
            try: importlib.import_module(mod)
            except Exception: print("MISSING", mod); ok = False
        print("python", sys.version.split()[0], "->", "OK" if ok else "请执行: python -m pip install pycryptodome pillow")
        return 0 if ok else 1
    if a.cmd == "styles":
        print(" ".join(PV.STYLES)); return 0
    if a.cmd == "templates":
        for f in sorted(TPL_DIR.glob("*.json")): print(f.stem, json.loads(f.read_text(encoding="utf-8")))
        return 0
    if a.cmd == "plan":
        cfg = json.loads((TPL_DIR / (a.template + ".json")).read_text(encoding="utf-8")) if a.template else {}
        for k in ("shape","lat","lon","size","n","alt","hspeed","vspeed","h_below","h_lat","h_lon","h_height","h_hspeed","h_vspeed","takeoff_height"):
            v = getattr(a, k, None)
            if v is not None: cfg[k] = v
        if a.closed: cfg["closed"] = (a.closed == "true")
        for k in ("heading","heading_edge","h_rel","h_dms","delay","turn","alts","max_points","climb","flight_yaw","stop_yaw","loop","over","enter","end"):
            v = getattr(a, k, None)
            if v is not None: cfg[k] = v
        for k in ("shape","lat","lon","size","n","alt","hspeed","vspeed"):
            if k not in cfg: cfg[k] = {"shape":"heart","lat":28.5239,"lon":115.27,"size":12,"n":32,"alt":30,"hspeed":4,"vspeed":2}[k]
        spec = make_spec(cfg)
        validate_spec(spec)
        for k in ("shape","size","n","closed"): spec.setdefault(k, cfg.get(k))
        spec["title"] = {"heart":"爱心航线","circle":"圆形航线","square":"方形航线","triangle":"三角航线","star":"星形航线","line":"直线航线","hexagon":"六边形航线","pentagon":"五边形航线","pent5":"五边形航线"}.get(cfg["shape"], cfg["shape"])
        overview = json.dumps(summary(_build_only(spec)), ensure_ascii=False)
        publish_preview_pair(
            spec, a.spec, a.preview,
            lambda png: render_png(spec, png, a.style, a.compass, a.wind, a.title)
        )
        print(overview)
        print("preview:", a.preview, "spec:", a.spec)
        return 0
    if a.cmd == "make":
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
        validate_spec(spec)
        check_observed_import_loss(spec.get("closed", False), spec["waypoints"])
        obj = build(spec, a.out)
        if a.preview: render_png(spec, a.preview, a.style, a.compass, a.wind, a.title)
        print(json.dumps(summary(obj), ensure_ascii=False)); return 0
    if a.cmd == "encode":
        encrypt_ld(json.loads(Path(a.json).read_text(encoding="utf-8")), a.out); return 0
    if a.cmd == "decode":
        s = json.dumps(decrypt_ld(a.ld), ensure_ascii=False, indent=1)
        if a.out: Path(a.out).write_text(s, encoding="utf-8")
        else: print(s)
        return 0
    if a.cmd == "verify":
        print(json.dumps(summary(decrypt_ld(a.ld)), ensure_ascii=False)); return 0
    if a.cmd == "fixed-stop":
        report = write_fixed_stop_template(
            a.original_ld, a.out_ld, a.seconds, read_file=decrypt_ld, write_file=encrypt_ld
        )
        print(json.dumps(report, ensure_ascii=False)); return 0
    if a.cmd == "edit":
        obj = decrypt_ld(a.in_ld); pts = obj["routeDesign"]["points"]
        if a.takeoff:
            t = split_fields(a.takeoff, 2, 5, "H")
            pts[0]["lat"], pts[0]["lon"] = checked_coordinates(t[0], t[1], "起飞点 H 的")
            for i, k in enumerate(("height","horSpeed","verSpeed"), 2):
                if len(t) > i: pts[0][k] = finite(t[i], "起飞点参数")
        for s_ in a.set_point:
            for one in s_.split(";"):
                fields = split_fields(one, 3, 6, "航点")
                i = checked_waypoint_index(fields[0], len(pts)-1)
                w = pts[i]
                w["lat"], w["lon"] = checked_coordinates(fields[1], fields[2], f"航点 {i} 的")
                for j, k in enumerate(("height","horSpeed","verSpeed"), 3):
                    if len(fields) > j: w[k] = finite(fields[j], f"航点 {i} 的参数")
        overrides = {key: finite(value, label) for key, value, label in
                     (("height", a.alt_all, "高度"), ("horSpeed", a.hspeed_all, "水平速度"),
                      ("verSpeed", a.vspeed_all, "垂直速度")) if value is not None}
        for w in pts[1:]:
            w.update(overrides)
            req = w.setdefault("require", {"kind":"copter","delay":0.0,"turn":"cooperation","climb":"cooperation","stopYaw":None,"flightYaw":None})
            if a.turn_all is not None: req["turn"] = TURN_ALIAS.get(a.turn_all, a.turn_all)
            if a.delay_all is not None: req["delay"] = finite(a.delay_all, "停留时间")
            if a.climb_all is not None: req["climb"] = CLIMB_ALIAS.get(a.climb_all, a.climb_all)
            if a.flight_yaw_all is not None: req["flightYaw"] = parse_opt_yaw(a.flight_yaw_all, "航线朝向")
            if a.stop_yaw_all is not None: req["stopYaw"] = parse_opt_yaw(a.stop_yaw_all, "停留朝向")
        validate_point_rows(pts)
        closed = (a.closed == "true") if a.closed is not None else obj["routeDesign"].get("closed", False)
        check_observed_import_loss(closed, pts[1:])
        if a.closed is not None: obj["routeDesign"]["closed"] = (a.closed == "true")
        if a.loop is not None: obj["routeDesign"]["loop"] = parse_loop(a.loop, len(pts) - 1)
        if a.over is not None: obj["routeDesign"]["over"] = OVER_ALIAS.get(a.over, a.over)
        if a.enter is not None: obj["routeDesign"]["enter"] = a.enter
        if a.end is not None: obj["routeDesign"]["end"] = a.end
        rebuild(obj); encrypt_ld(obj, a.out_ld); print(json.dumps(summary(obj), ensure_ascii=False)); return 0
    return 0

def build_from_spec(spec):
    # spec from plan(): waypoints have lat/lon/alt/hspeed/vspeed, takeoff dict
    out = dict(spec)
    return build(out, spec.get("out", "")) if spec.get("out") else _build_only(out)
def _build_only(spec):
    H = spec["takeoff"]; used = set(); pts = []
    def nid():
        while True:
            v = random.randint(10000000, 99999999)
            if v not in used: used.add(v); return v
    pts.append(_pt(nid(), H["lat"], H["lon"], H.get("height",50), H.get("horSpeed",5), H.get("verSpeed",2),
                   H.get("delay",0.0), H.get("turn","cooperation"), H.get("climb","cooperation"),
                   H.get("stopYaw"), H.get("flightYaw")))
    for w in spec["waypoints"]:
        pts.append(_pt(nid(), w["lat"], w["lon"], w.get("alt",30), w.get("hspeed",4), w.get("vspeed",2),
                       w.get("delay",0.0), w.get("turn","cooperation"), w.get("climb","cooperation"),
                       w.get("stopYaw"), w.get("flightYaw")))
    over = OVER_ALIAS.get(spec.get("over", "rtl"), spec.get("over", "rtl"))
    loop = spec.get("loop", list(NO_REPEAT))
    if isinstance(loop, str) or isinstance(loop, int):
        loop = parse_loop(loop, len(spec["waypoints"]))
    obj = {"cTakeOffHeight": float(spec.get("takeOffHeight", 10.0)), "missionItems": [],
           "routeDesign": {"version":1,"missionSequence":[],"points":pts,"takeoff":None,"landing":None,"geometry":{},
                           "closed":bool(spec.get("closed", False)),"enter":int(spec.get("enter", 1)),
                           "end":int(spec.get("end", 0)),"over":over,"loop":list(loop)}}
    rebuild(obj); return obj



def _rdp(pts, eps):
    if len(pts) < 3: return pts
    a, b = pts[0], pts[-1]; dx=b[0]-a[0]; dy=b[1]-a[1]; L2=dx*dx+dy*dy; dm=0.0; idx=0
    for i in range(1, len(pts)-1):
        p=pts[i]
        t=0.0 if L2==0 else max(0.0, min(1.0, ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/L2))
        d=math.hypot(p[0]-(a[0]+t*dx), p[1]-(a[1]+t*dy))
        if d>dm: dm=d; idx=i
    if dm>eps:
        return _rdp(pts[:idx+1], eps)[:-1] + _rdp(pts[idx:], eps)
    return [a, b]
def _limit_pts(pts, maxp):
    if not maxp or len(pts) <= maxp: return pts
    lo, hi = 0.01, 10000.0; best = pts
    for _ in range(30):
        mid=(lo+hi)/2; r=_rdp(pts, mid)
        if len(r) <= maxp: best=r; hi=mid
        else: lo=mid
    return best

# ================= business additions =================
import re as _re
# Original names are distinct; recognizing a name does not establish that
# the native task records can be rebuilt correctly for that mode.
TURN_ALIAS = {"协调转弯":"cooperation","停止转弯":"stop","定点转弯":"loiterCooperation",
              "自适应协调转弯":"adjustCooperation","不转弯":"noCooperation",
              "cooperation":"cooperation","stop":"stop","loiterCooperation":"loiterCooperation",
              "adjustCooperation":"adjustCooperation","noCooperation":"noCooperation"}
CLIMB_ALIAS = {"协调爬升":"cooperation","定点爬升":"stop","cooperation":"cooperation","stop":"stop"}
OVER_ALIAS = {"返航":"rtl","就地悬停":"loiter","悬停":"loiter","rtl":"rtl","loiter":"loiter"}
def parse_opt_yaw(x, label="朝向"):
    s = str(x).strip().lower()
    if s in ("none", "null", "off", "不指定", "无", ""):
        return None
    return finite(s, label) % 360.0
def parse_loop(val, n_wps):
    if isinstance(val, (list, tuple)):
        return list(validate_loop(val, n_wps))
    s = str(val).strip().lower()
    if s in ("0", "none", "off", "false", "不循环"):
        return list(NO_REPEAT)
    parts = [p.strip() for p in _re.split(r"[,，]", s) if p.strip()]
    def _cnt(tok):
        if tok in ("inf", "infinite", "loop", "无限", "无限循环", "循环"):
            return LOOP_INFINITE
        if not _re.fullmatch(r"\d+", tok):
            raise ValueError(f"循环次数无效：{tok}")
        return int(tok)
    if len(parts) == 1:
        c = _cnt(parts[0])
        return list(NO_REPEAT) if c == 0 else list(validate_loop([c, 1, max(1, n_wps), "all"], n_wps))
    if len(parts) in (3, 4):
        c = _cnt(parts[0])
        st, ed = int(parts[1]), int(parts[2])
        mode = parts[3] if len(parts) == 4 else ("all" if (st == 1 and ed == n_wps) else "partial")
        mode = {"全部": "all", "全部循环": "all", "部分": "partial", "部分循环": "partial"}.get(mode, mode)
        return list(validate_loop([c, st, ed, mode], n_wps))
    raise ValueError(f"无法解析循环设置：{val}")
_DIRS = {"N":0,"NE":45,"E":90,"SE":135,"S":180,"SW":225,"SWE":225,"W":270,"NW":315,
         "ES":135,"EN":45,"WN":315,"WS":225,"NE":45,"SE":135,"SW":225,"NW":315}
def parse_bearing(x):
    if isinstance(x,(int,float)): return float(x)%360
    s=str(x).strip(); up=s.upper().replace(" ","")
    if _re.fullmatch(r"-?\d+(\.\d+)?", s): return float(s)%360
    if up in _DIRS: return float(_DIRS[up])
    m=_re.match(r"([东南西北])(?:偏)?([东南西北])?([0-9.]+)?", s)
    if m:
        base={"北":0,"东":90,"南":180,"西":270}[m.group(1)]
        deg=float(m.group(3) or 0); toward=m.group(2)
        table={("北","东"):deg,("北","西"):-deg,("东","南"):deg,("东","北"):-deg,
               ("南","西"):deg,("南","东"):-deg,("西","北"):deg,("西","南"):-deg}
        return (base + table.get((m.group(1), toward), 0.0)) % 360
    raise SystemExit("cannot parse bearing: "+str(x))
def shape_enu2(shape, size, n):
    if shape in ("hexagon","pentagon"):
        k = 6 if shape=="hexagon" else 5
        R = size/(2*math.sin(math.pi/k))
        return [(R*math.cos(math.pi/2+i*2*math.pi/k), R*math.sin(math.pi/2+i*2*math.pi/k)) for i in range(k)]
    return shape_enu(shape, size, n)
def _pt(id_, lat, lon, alt, h=4.0, v=2.0, delay=0.0, turn="cooperation", climb="cooperation", stop_yaw=None, flight_yaw=None):
    return {"id":id_,"type":"normal","lat":float(lat),"lon":float(lon),"height":float(alt),"horSpeed":float(h),"verSpeed":float(v),
            "commands":[],"require":{"kind":"copter","delay":float(delay),"turn":TURN_ALIAS.get(turn,turn),
            "climb":CLIMB_ALIAS.get(climb,climb),
            "stopYaw":None if stop_yaw is None else float(stop_yaw),
            "flightYaw":None if flight_yaw is None else float(flight_yaw)}}
def make_spec(cfg):
    lat0, lon0 = checked_coordinates(cfg["lat"], cfg["lon"], "图形中心的")
    if cfg.get("enu"):
        en = [(float(p[0]), float(p[1])) for p in cfg["enu"]]
    else:
        en = shape_enu2(cfg["shape"], float(cfg["size"]), int(cfg["n"]))
    if cfg.get("max_points"): en = _limit_pts(en, int(cfg["max_points"]))
    if not en:
        raise ValueError("预览数据至少需要一个航点")
    hlat, hlon = cfg.get("h_lat"), cfg.get("h_lon")
    if cfg.get("h_dms"):
        if hlat is not None or hlon is not None:
            raise ValueError("H 的十进制度坐标和带方向的坐标只能选一种")
        hlat, hlon = parse_latlon(cfg["h_dms"])
    elif hlat is not None or hlon is not None:
        if hlat is None or hlon is None:
            raise ValueError("须同时提供 H 纬度和 H 经度")
        hlat, hlon = checked_coordinates(hlat, hlon, "起飞点 H 的")
    if hlat is not None and cfg.get("h_rel"):
        raise ValueError("H 的绝对坐标和相对位置只能选一种")
    if cfg.get("via"):
        if hlat is None or hlon is None: raise SystemExit("via 需要 H 坐标（--h-lat/--h-lon 或 --h-dms）")
        e0 = n0 = 0.0
        for leg in str(cfg["via"]).split(";"):
            if not leg.strip(): continue
            dr, ds = leg.split(","); bb = parse_bearing(dr); ds = float(ds)
            e0 += math.sin(math.radians(bb)) * ds; n0 += math.cos(math.radians(bb)) * ds
        vlat, vlon = to_latlon(hlat, hlon, e0, n0)
    if cfg.get("heading") is not None:
        edge = str(cfg.get("heading_edge","1-2")).split("-")
        if len(edge) != 2:
            raise ValueError("基准边需要两个航点编号，例如 1-2")
        i, j = [checked_waypoint_index(k, len(en))-1 for k in edge]
        if i == j or en[i] == en[j]:
            raise ValueError("基准边不能使用同一点")
        b0 = math.degrees(math.atan2(en[j][0]-en[i][0], en[j][1]-en[i][1])) % 360
        dr = math.radians(b0 - finite(cfg["heading"], "基准方位角")); c, s = math.cos(dr), math.sin(dr)
        en = [(e*c - nn*s, e*s + nn*c) for e, nn in en]
    if cfg.get("via"):
        lat0, lon0 = to_latlon(vlat, vlon, -en[0][0], -en[0][1])
    alts = cfg.get("alts")
    if isinstance(alts, str): alts = [float(x) for x in alts.split(",")]
    wps = []
    for k, (e, nn) in enumerate(en):
        lat, lon = to_latlon(lat0, lon0, e, nn)
        w = {"lat":lat,"lon":lon,"alt":float(cfg["alt"]),"hspeed":float(cfg["hspeed"]),"vspeed":float(cfg["vspeed"])}
        if alts and k < len(alts): w["alt"] = float(alts[k])
        if cfg.get("delay") is not None: w["delay"] = float(cfg["delay"])
        if cfg.get("turn"): w["turn"] = TURN_ALIAS.get(cfg["turn"], cfg["turn"])
        if cfg.get("climb"): w["climb"] = CLIMB_ALIAS.get(cfg["climb"], cfg["climb"])
        if cfg.get("flight_yaw") is not None: w["flightYaw"] = float(cfg["flight_yaw"]) % 360.0
        if cfg.get("stop_yaw") is not None: w["stopYaw"] = float(cfg["stop_yaw"]) % 360.0
        wps.append(w)
    if hlat is None and cfg.get("h_rel"):
        index, dr, dist = split_fields(str(cfg["h_rel"]), 3, 3, "H 相对位置")
        i = checked_waypoint_index(index, len(wps))-1
        b = parse_bearing(dr)
        dist = finite(dist, "H 相对距离")
        if dist < 0:
            raise ValueError("H 相对距离不能为负")
        wp=wps[i]
        hlat, hlon = to_latlon(wp["lat"], wp["lon"], math.sin(math.radians(b))*dist, math.cos(math.radians(b))*dist)
    if hlat is None or hlon is None:
        hlat, hlon = to_latlon(lat0, lon0, 0.0, min(nn for _, nn in en) - float(cfg.get("h_below", 60)))
    spec_out = {"takeoff":{"lat":hlat,"lon":hlon,"height":float(cfg.get("h_height",50)),"horSpeed":float(cfg.get("h_hspeed",5)),"verSpeed":float(cfg.get("h_vspeed",2))},
                "waypoints":wps,"closed":bool(cfg.get("closed")),"takeOffHeight":float(cfg.get("takeoff_height",10.0))}
    if cfg.get("loop") is not None: spec_out["loop"] = parse_loop(cfg["loop"], len(wps))
    if cfg.get("over") is not None: spec_out["over"] = OVER_ALIAS.get(cfg["over"], cfg["over"])
    if cfg.get("enter") is not None: spec_out["enter"] = int(cfg["enter"])
    if cfg.get("end") is not None: spec_out["end"] = int(cfg["end"])
    return spec_out
def build(spec, out_path):
    obj = _build_only(spec)
    encrypt_ld(obj, out_path)
    return obj

if __name__ == "__main__":
    try:
        sys.exit(main())
    except PreviewOutputError as exc:
        sys.exit(f"预览输出失败：{exc}")
    except ValueError as exc:
        sys.exit(f"航线参数错误：{exc}")