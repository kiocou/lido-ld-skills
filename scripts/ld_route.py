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
def render_png(spec, path):
    try:
        from PIL import Image, ImageDraw
    except Exception:
        raise SystemExit("需要 Pillow: python -m pip install pillow")
    H_ = spec["takeoff"]; wp = spec["waypoints"]
    en = [enu(w["lat"], w["lon"], H_["lat"], H_["lon"]) for w in wp]
    seq_en = list(en) + ([en[0]] if (spec.get("closed") and en) else [])
    allp = en + [(0.0, 0.0)]
    xs = [p[0] for p in allp]; ys = [p[1] for p in allp]
    W = 900; m = 80
    span = max(max(xs)-min(xs), max(ys)-min(ys), 1e-6)
    k = (W - 2*m) / span
    def P(e, n): return (W/2 + (e - (max(xs)+min(xs))/2) * k, W/2 - (n - (max(ys)+min(ys))/2) * k)
    im = Image.new("RGB", (W, W), "white"); d = ImageDraw.Draw(im)
    d.line([P(e, n) for e, n in seq_en], fill=(224, 36, 94), width=3)
    for i, (e, n) in enumerate(en):
        x, y = P(e, n); d.ellipse([x-4, y-4, x+4, y+4], fill=(224, 36, 94))
        if len(en) <= 45: d.text((x+6, y-6), str(i+1), fill=(90, 90, 90))
    hx, hy = P(0, 0); d.ellipse([hx-8, hy-8, hx+8, hy+8], outline=(30, 100, 220), width=3); d.text((hx+10, hy+6), "H", fill=(30, 100, 220))
    d.text((m, 20), "%s  waypoints=%d  alt=%.0f  h=%.1f v=%.1f" % (spec.get("title","route"), len(spec["waypoints"]), spec["waypoints"][0]["alt"], spec["waypoints"][0]["hspeed"], spec["waypoints"][0]["vspeed"]), fill=(40,40,40))
    d.text((m, W-30), "H takeoff: %.7f, %.7f" % (H_["lat"], H_["lon"]), fill=(30, 100, 220))
    im.save(path); return path

# ---------- CLI ----------
def main():
    ap = argparse.ArgumentParser(prog="ld_route")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("doctor")
    sp.add_parser("templates")
    p = sp.add_parser("plan")
    for k in ("--template","--shape"): p.add_argument(k)
    for k in ("--lat","--lon","--size","--n","--alt","--hspeed","--vspeed","--h-below","--h-lat","--h-lon","--h-height","--h-hspeed","--h-vspeed","--takeoff-height"):
        p.add_argument(k, type=int if k == "--n" else float)
    p.add_argument("--closed", choices=["true","false"]); p.add_argument("--spec", required=True); p.add_argument("--preview", required=True)
    m = sp.add_parser("make"); m.add_argument("spec"); m.add_argument("out"); m.add_argument("--preview")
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
    if a.cmd == "templates":
        for f in sorted(TPL_DIR.glob("*.json")): print(f.stem, json.loads(f.read_text(encoding="utf-8")))
        return 0
    if a.cmd == "plan":
        cfg = json.loads((TPL_DIR / (a.template + ".json")).read_text(encoding="utf-8")) if a.template else {}
        for k in ("shape","lat","lon","size","n","alt","hspeed","vspeed","h_below","h_lat","h_lon","h_height","h_hspeed","h_vspeed","takeoff_height"):
            v = getattr(a, k, None)
            if v is not None: cfg[k] = v
        if a.closed: cfg["closed"] = (a.closed == "true")
        for k in ("shape","lat","lon","size","n","alt","hspeed","vspeed"):
            if k not in cfg: cfg[k] = {"shape":"heart","lat":28.5239,"lon":115.27,"size":12,"n":32,"alt":30,"hspeed":4,"vspeed":2}[k]
        spec = make_spec(cfg)
        for k in ("shape","size","n","closed"): spec.setdefault(k, cfg.get(k))
        spec["title"] = cfg["shape"]
        Path(a.spec).write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
        render_png(spec, a.preview); print(json.dumps(summary(build_from_spec(spec)), ensure_ascii=False)); print("preview:", a.preview, "spec:", a.spec)
        return 0
    if a.cmd == "make":
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8")); obj = build(spec, a.out)
        if a.preview: render_png(spec, a.preview)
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

if __name__ == "__main__":
    sys.exit(main())