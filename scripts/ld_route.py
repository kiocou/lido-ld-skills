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
    return {"param1":0.0,"param2":0.0,"param3":0.0,"param4":0.0,"x":int(round(lat*1e7)),"y":int(round(lon*1e7)),"z":float(z),"mavCmd":16,"frame":3}
def _spd(h, v):
    return [{"param1":float(i),"param2":float(h if i==1 else v),"param3":-float(v),"param4":0.0,"x":0,"y":0,"z":0.0,"mavCmd":178,"frame":3} for i in (1,2,3)]
RTL = {"param1":0.0,"param2":0.0,"param3":0.0,"param4":0.0,"x":225117033,"y":1134426712,"z":0.0,"mavCmd":20,"frame":3}
def _pt(id_, lat, lon, alt, h=4.0, v=2.0):
    return {"id":id_,"type":"normal","lat":float(lat),"lon":float(lon),"height":float(alt),"horSpeed":float(h),"verSpeed":float(v),
            "commands":[],"require":{"kind":"copter","delay":0.0,"turn":"cooperation","climb":"cooperation","stopYaw":None,"flightYaw":None}}
def rebuild(obj):
    rs = obj["routeDesign"]; pts = rs["points"]; h = pts[0]
    items = [_nav(h["lat"], h["lon"], h.get("height", 50))]
    for w in pts[1:]:
        items += _spd(w.get("horSpeed", 4), w.get("verSpeed", 2)); items.append(_nav(w["lat"], w["lon"], w.get("height", 30)))
    items.append(copy.deepcopy(RTL))
    obj["missionItems"] = items; rs["missionSequence"] = items
    rs["geometry"] = {"frame":{"model":"WGS84-ENU-ellipsoid-surface","version":1,"origin":{"latitude":h["lat"],"longitude":h["lon"]}},
                      "coordinates":[{"id":w["id"],"geographic":{"latitude":w["lat"],"longitude":w["lon"]},"planar":list(enu(w["lat"],w["lon"],h["lat"],h["lon"])),"source":"geographic"} for w in pts[1:]]}
    for k, v in (("version",1),("takeoff",None),("landing",None),("closed",False),("enter",1),("end",0),("over","rtl"),("loop",[0,1,1,"all"])):
        rs.setdefault(k, v)
    obj.setdefault("cTakeOffHeight", 10.0)
    return obj
def build(spec, out_path):
    H = spec["takeoff"]; used = set()
    def nid():
        while True:
            v = random.randint(10000000, 99999999)
            if v not in used: used.add(v); return v
    pts = [_pt(nid(), H["lat"], H["lon"], H.get("height", 50), H.get("horSpeed", 5), H.get("verSpeed", 2))]
    for w in spec["waypoints"]:
        pts.append(_pt(nid(), w["lat"], w["lon"], w.get("alt", 30), w.get("hspeed", 4), w.get("vspeed", 2)))
    obj = {"cTakeOffHeight": float(spec.get("takeOffHeight", 10.0)), "missionItems": [],
           "routeDesign": {"version":1,"missionSequence":[],"points":pts,"takeoff":None,"landing":None,"geometry":{},
                           "closed":bool(spec.get("closed", False)),"enter":int(spec.get("enter",1)),"end":int(spec.get("end",0)),
                           "over":spec.get("over","rtl"),"loop":spec.get("loop",[0,1,1,"all"])}}
    rebuild(obj); encrypt_ld(obj, out_path); return obj
def summary(obj):
    pts = obj["routeDesign"]["points"]; h = pts[0]
    return {"takeoff":[h["lat"],h["lon"],h["height"],h["horSpeed"],h["verSpeed"]],"waypoints":len(pts)-1,
            "missionItems":len(obj["missionItems"]),"closed":bool(obj["routeDesign"].get("closed"))}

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
        return [((size if i%2==0 else size*0.38)*math.cos(math.pi/2+i*math.pi/n), (size if i%2==0 else size*0.38)*math.sin(math.pi/2+i*math.pi/n)) for i in range(n)]
    if shape == "line": return [(-size,0.0),(size,0.0)]
    raise SystemExit("unknown shape: "+shape)

def make_spec(cfg):
    lat0, lon0 = float(cfg["lat"]), float(cfg["lon"])
    en = shape_enu(cfg["shape"], float(cfg["size"]), int(cfg["n"]))
    wps = [dict(zip(("lat","lon"), to_latlon(lat0, lon0, e, n))) for e, n in en]
    for w in wps: w.update(alt=float(cfg["alt"]), hspeed=float(cfg["hspeed"]), vspeed=float(cfg["vspeed"]))
    hlat = cfg.get("h_lat"); hlon = cfg.get("h_lon")
    if hlat is None or hlon is None:
        hlat, hlon = to_latlon(lat0, lon0, 0.0, min(n for _, n in en) - float(cfg.get("h_below", 60)))
    return {"takeoff":{"lat":hlat,"lon":hlon,"height":float(cfg.get("h_height",50)),"horSpeed":float(cfg.get("h_hspeed",5)),"verSpeed":float(cfg.get("h_vspeed",2))},
            "waypoints":wps,"closed":bool(cfg.get("closed")),"takeOffHeight":float(cfg.get("takeoff_height",10.0))}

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
    p.add_argument("--style", default="blueprint"); p.add_argument("--compass", default="N"); p.add_argument("--wind"); p.add_argument("--title")
    p.add_argument("--heading", type=float); p.add_argument("--heading-edge", default="1-2"); p.add_argument("--h-rel"); p.add_argument("--h-dms"); p.add_argument("--delay", type=float); p.add_argument("--turn"); p.add_argument("--alts"); p.add_argument("--max-points", type=int, default=64)
    m = sp.add_parser("make"); m.add_argument("spec"); m.add_argument("out"); m.add_argument("--preview")
    m.add_argument("--style", default="blueprint"); m.add_argument("--compass", default="N"); m.add_argument("--wind"); m.add_argument("--title")
    e = sp.add_parser("encode"); e.add_argument("json"); e.add_argument("out")
    d = sp.add_parser("decode"); d.add_argument("ld"); d.add_argument("--out")
    v = sp.add_parser("verify"); v.add_argument("ld")
    ed = sp.add_parser("edit"); ed.add_argument("in_ld"); ed.add_argument("out_ld")
    ed.add_argument("--takeoff"); ed.add_argument("--set-point", action="append", default=[])
    ed.add_argument("--alt-all", type=float); ed.add_argument("--hspeed-all", type=float); ed.add_argument("--vspeed-all", type=float)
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
        for k in ("heading","heading_edge","h_rel","h_dms","delay","turn","alts","max_points"):
            v = getattr(a, k, None)
            if v is not None: cfg[k] = v
        for k in ("shape","lat","lon","size","n","alt","hspeed","vspeed"):
            if k not in cfg: cfg[k] = {"shape":"heart","lat":28.5239,"lon":115.27,"size":12,"n":32,"alt":30,"hspeed":4,"vspeed":2}[k]
        spec = make_spec(cfg)
        for k in ("shape","size","n","closed"): spec.setdefault(k, cfg.get(k))
        spec["title"] = {"heart":"爱心航线","circle":"圆形航线","square":"方形航线","triangle":"三角航线","star":"星形航线","line":"直线航线","hexagon":"六边形航线","pentagon":"五边形航线","pent5":"五边形航线"}.get(cfg["shape"], cfg["shape"])
        Path(a.spec).write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
        render_png(spec, a.preview, a.style, a.compass, a.wind, a.title); print(json.dumps(summary(build_from_spec(spec)), ensure_ascii=False)); print("preview:", a.preview, "spec:", a.spec)
        return 0
    if a.cmd == "make":
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8")); obj = build(spec, a.out)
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
    if a.cmd == "edit":
        obj = decrypt_ld(a.in_ld); pts = obj["routeDesign"]["points"]
        if a.takeoff:
            t = [float(x) for x in a.takeoff.split(",")]; pts[0]["lat"], pts[0]["lon"] = t[0], t[1]
            for i, k in enumerate(("height","horSpeed","verSpeed"), 2):
                if len(t) > i: pts[0][k] = t[i]
        for s_ in a.set_point:
            for one in s_.split(";"):
                f = [float(x) for x in one.split(",")]; i = int(f[0])
                w = pts[i]; w["lat"], w["lon"] = f[1], f[2]
                for j, k in enumerate(("height","horSpeed","verSpeed"), 3):
                    if len(f) > j: w[k] = f[j]
        for w in pts[1:]:
            if a.alt_all is not None: w["height"] = a.alt_all
            if a.hspeed_all is not None: w["horSpeed"] = a.hspeed_all
            if a.vspeed_all is not None: w["verSpeed"] = a.vspeed_all
        if a.closed: obj["routeDesign"]["closed"] = (a.closed == "true")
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
    pts.append(_pt(nid(), H["lat"], H["lon"], H.get("height",50), H.get("horSpeed",5), H.get("verSpeed",2)))
    for w in spec["waypoints"]: pts.append(_pt(nid(), w["lat"], w["lon"], w.get("alt",30), w.get("hspeed",4), w.get("vspeed",2)))
    obj = {"cTakeOffHeight": float(spec.get("takeOffHeight", 10.0)), "missionItems": [],
           "routeDesign": {"version":1,"missionSequence":[],"points":pts,"takeoff":None,"landing":None,"geometry":{},
                           "closed":bool(spec.get("closed", False)),"enter":1,"end":0,"over":"rtl","loop":[0,1,1,"all"]}}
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
TURN_ALIAS = {"协调转弯":"cooperation","停止转弯":"noCooperation","定点转弯":"loiterCooperation",
              "cooperation":"cooperation","noCooperation":"noCooperation","loiterCooperation":"loiterCooperation"}
_DIRS = {"N":0,"NE":45,"E":90,"SE":135,"S":180,"SW":225,"SWE":225,"W":270,"NW":315,
         "ES":135,"EN":45,"WN":315,"WS":225,"NE":45,"SE":135,"SW":225,"NW":315}
def _dms_one(x):
    x = str(x).strip()
    neg = -1 if (x.startswith("-") or x.upper().endswith(("W","S"))) else 1
    m = _re.findall(r"\d+(?:\.\d+)?", x)
    if not m: return float(x)
    v = [float(a) for a in m[:3]]
    d = v[0] if len(v) == 1 else (v[0]+v[1]/60 if len(v) == 2 else v[0]+v[1]/60+v[2]/3600)
    return neg*d
def parse_latlon(s):
    parts = [p for p in _re.split(r"[,，]", str(s)) if p.strip()]
    return _dms_one(parts[0]), _dms_one(parts[1])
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
def _pt(id_, lat, lon, alt, h=4.0, v=2.0, delay=0.0, turn="cooperation"):
    return {"id":id_,"type":"normal","lat":float(lat),"lon":float(lon),"height":float(alt),"horSpeed":float(h),"verSpeed":float(v),
            "commands":[],"require":{"kind":"copter","delay":float(delay),"turn":TURN_ALIAS.get(turn,turn),"climb":"cooperation","stopYaw":None,"flightYaw":None}}
def make_spec(cfg):
    lat0, lon0 = float(cfg["lat"]), float(cfg["lon"])
    if cfg.get("enu"):
        en = [(float(p[0]), float(p[1])) for p in cfg["enu"]]
    else:
        en = shape_enu2(cfg["shape"], float(cfg["size"]), int(cfg["n"]))
    if cfg.get("max_points"): en = _limit_pts(en, int(cfg["max_points"]))
    hlat, hlon = cfg.get("h_lat"), cfg.get("h_lon")
    if cfg.get("h_dms"): hlat, hlon = parse_latlon(cfg["h_dms"])
    if cfg.get("via"):
        if hlat is None or hlon is None: raise SystemExit("via 需要 H 坐标（--h-lat/--h-lon 或 --h-dms）")
        e0 = n0 = 0.0
        for leg in str(cfg["via"]).split(";"):
            if not leg.strip(): continue
            dr, ds = leg.split(","); bb = parse_bearing(dr); ds = float(ds)
            e0 += math.sin(math.radians(bb)) * ds; n0 += math.cos(math.radians(bb)) * ds
        vlat, vlon = to_latlon(hlat, hlon, e0, n0)
    if cfg.get("heading") is not None:
        i, j = [int(x)-1 for x in str(cfg.get("heading_edge","1-2")).split("-")]
        b0 = math.degrees(math.atan2(en[j][0]-en[i][0], en[j][1]-en[i][1])) % 360
        dr = math.radians(b0 - float(cfg["heading"])); c, s = math.cos(dr), math.sin(dr)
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
        wps.append(w)
    hlat, hlon = cfg.get("h_lat"), cfg.get("h_lon")
    if cfg.get("h_dms"): hlat, hlon = parse_latlon(cfg["h_dms"])
    if (hlat is None or hlon is None) and cfg.get("h_rel"):
        i, dr, dist = str(cfg["h_rel"]).split(","); i=int(i)-1; b=parse_bearing(dr); dist=float(dist)
        wp=wps[i]
        hlat, hlon = to_latlon(wp["lat"], wp["lon"], math.sin(math.radians(b))*dist, math.cos(math.radians(b))*dist)
    if hlat is None or hlon is None:
        hlat, hlon = to_latlon(lat0, lon0, 0.0, min(nn for _, nn in en) - float(cfg.get("h_below", 60)))
    return {"takeoff":{"lat":hlat,"lon":hlon,"height":float(cfg.get("h_height",50)),"horSpeed":float(cfg.get("h_hspeed",5)),"verSpeed":float(cfg.get("h_vspeed",2))},
            "waypoints":wps,"closed":bool(cfg.get("closed")),"takeOffHeight":float(cfg.get("takeoff_height",10.0))}
def build(spec, out_path):
    H = spec["takeoff"]; used=set()
    def nid():
        while True:
            v=random.randint(10000000,99999999)
            if v not in used: used.add(v); return v
    pts=[_pt(nid(), H["lat"], H["lon"], H.get("height",50), H.get("horSpeed",5), H.get("verSpeed",2), H.get("delay",0.0), H.get("turn","cooperation"))]
    for w in spec["waypoints"]:
        pts.append(_pt(nid(), w["lat"], w["lon"], w.get("alt",30), w.get("hspeed",4), w.get("vspeed",2), w.get("delay",0.0), w.get("turn","cooperation")))
    obj={"cTakeOffHeight":float(spec.get("takeOffHeight",10.0)),"missionItems":[],
         "routeDesign":{"version":1,"missionSequence":[],"points":pts,"takeoff":None,"landing":None,"geometry":{},
                        "closed":bool(spec.get("closed",False)),"enter":int(spec.get("enter",1)),"end":int(spec.get("end",0)),
                        "over":spec.get("over","rtl"),"loop":spec.get("loop",[0,1,1,"all"])}}
    rebuild(obj); encrypt_ld(obj,out_path); return obj

if __name__ == "__main__":
    sys.exit(main())