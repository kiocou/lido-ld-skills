#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离线 .ld 航线生成器 (凌动地面站 LingDongGS) - 不依赖地面站主程序。
格式: "0024" + base64(16字节 IV) + base64(AES-256-SIC(CTR, nonce空, 初值=IV)/PKCS7(JSON))
"""
import argparse, base64, copy, json, math, os, random, sys
from pathlib import Path
from Crypto.Cipher import AES

KEY = b"77303d5fb280709fcbb7a0790e1bf54d"

# ---------- 容器 ----------
def _split_ld(s):
    b = s[4:]; i = b.find("==")
    return base64.b64decode(b[:i+2]), base64.b64decode(b[i+2:])

def decrypt_ld(path):
    s = Path(path).read_bytes().decode("ascii", "ignore")
    iv, ct = _split_ld(s)
    pt = AES.new(KEY, AES.MODE_CTR, nonce=b"", initial_value=iv).decrypt(ct)
    q = pt[-1]
    return json.loads(pt[:-q].decode("utf-8"))

def encrypt_ld(obj, path, iv=None):
    if iv is None: iv = os.urandom(16)
    raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    q = 16 - (len(raw) % 16); raw += bytes([q]) * q
    ct = AES.new(KEY, AES.MODE_CTR, nonce=b"", initial_value=iv).encrypt(raw)
    Path(path).write_text("0024" + base64.b64encode(iv).decode() + base64.b64encode(ct).decode(), encoding="ascii")
    return path

# ---------- 几何 ----------
_A = 6378137.0; _F = 1/298.257223563; _E2 = _F * (2 - _F)
def _ecef(lat, lon, h=0.0):
    la, lo = math.radians(lat), math.radians(lon)
    n = _A / math.sqrt(1 - _E2 * math.sin(la)**2)
    return ((n+h)*math.cos(la)*math.cos(lo), (n+h)*math.cos(la)*math.sin(lo), (n*(1-_E2)+h)*math.sin(la))
def enu(lat, lon, olat, olon):
    x, y, z = _ecef(lat, lon); x0, y0, z0 = _ecef(olat, olon)
    dx, dy, dz = x-x0, y-y0, z-z0
    la, lo = math.radians(olat), math.radians(olon)
    return [-math.sin(lo)*dx + math.cos(lo)*dy,
            -math.sin(la)*math.cos(lo)*dx - math.sin(la)*math.sin(lo)*dy + math.cos(la)*dz]
def enu_to_latlon(olat, olon, e, n):
    lat = olat + n / 111132.0
    lon = olon + e / (111320.0 * math.cos(math.radians(olat)))
    return lat, lon

# ---------- 任务项 ----------
def _mi_nav(lat, lon, z):
    return {"param1": 0.0, "param2": 0.0, "param3": 0.0, "param4": 0.0,
            "x": int(round(lat*1e7)), "y": int(round(lon*1e7)), "z": float(z), "mavCmd": 16, "frame": 3}
def _mi_spd(h, v):
    return [
        {"param1": 1.0, "param2": float(h), "param3": -float(v), "param4": 0.0, "x": 0, "y": 0, "z": 0.0, "mavCmd": 178, "frame": 3},
        {"param1": 2.0, "param2": float(v), "param3": -float(v), "param4": 0.0, "x": 0, "y": 0, "z": 0.0, "mavCmd": 178, "frame": 3},
        {"param1": 3.0, "param2": float(v), "param3": -float(v), "param4": 0.0, "x": 0, "y": 0, "z": 0.0, "mavCmd": 178, "frame": 3},
    ]
def _rtl():
    return {"param1": 0.0, "param2": 0.0, "param3": 0.0, "param4": 0.0,
            "x": 225117033, "y": 1134426712, "z": 0.0, "mavCmd": 20, "frame": 3}

def _point(id_, lat, lon, alt, h=4.0, v=2.0):
    return {"id": id_, "type": "normal", "lat": float(lat), "lon": float(lon), "height": float(alt),
            "horSpeed": float(h), "verSpeed": float(v), "commands": [],
            "require": {"kind": "copter", "delay": 0.0, "turn": "cooperation", "climb": "cooperation",
                        "stopYaw": None, "flightYaw": None}}

def rebuild(obj):
    """按 routeDesign.points 重算 missionItems / missionSequence / geometry。points[0]=H, points[1:]=航点。"""
    rs = obj.get("routeDesign", {})
    pts = rs.get("points") or []
    if not pts: raise ValueError("routeDesign.points 为空")
    h = pts[0]; wps = pts[1:]
    items = [_mi_nav(h["lat"], h["lon"], h.get("height", 50.0))]
    for w in wps:
        items += _mi_spd(w.get("horSpeed", 4.0), w.get("verSpeed", 2.0))
        items.append(_mi_nav(w["lat"], w["lon"], w.get("height", 30.0)))
    items.append(_rtl())
    obj["missionItems"] = items
    rs["missionSequence"] = items
    rs["geometry"] = {"frame": {"model": "WGS84-ENU-ellipsoid-surface", "version": 1,
                               "origin": {"latitude": h["lat"], "longitude": h["lon"]}},
                      "coordinates": [{"id": w.get("id"), "geographic": {"latitude": w["lat"], "longitude": w["lon"]},
                                       "planar": enu(w["lat"], w["lon"], h["lat"], h["lon"]), "source": "geographic"}
                                      for w in wps]}
    rs.setdefault("version", 1); rs.setdefault("takeoff", None); rs.setdefault("landing", None)
    rs.setdefault("closed", False); rs.setdefault("enter", 1); rs.setdefault("end", 0)
    rs.setdefault("over", "rtl"); rs.setdefault("loop", [0, 1, 1, "all"])
    obj["routeDesign"] = rs
    obj.setdefault("cTakeOffHeight", 10.0)
    return obj

def build(spec, out_path):
    H = spec["takeoff"]; wps = spec["waypoints"]
    pts = [_point(H.get("id", random.randint(10000000, 99999999)), H["lat"], H["lon"],
                  H.get("height", 50.0), H.get("horSpeed", 5.0), H.get("verSpeed", 2.0))]
    used = {pts[0]["id"]}
    for w in wps:
        while True:
            pid = w.get("id") or random.randint(10000000, 99999999)
            if pid not in used: used.add(pid); break
        pts.append(_point(pid, w["lat"], w["lon"], w.get("alt", 30.0), w.get("hspeed", 4.0), w.get("vspeed", 2.0)))
    obj = {"cTakeOffHeight": float(spec.get("takeOffHeight", 10.0)), "missionItems": [],
           "routeDesign": {"version": 1, "missionSequence": [], "points": pts, "takeoff": None, "landing": None,
                           "geometry": {}, "closed": bool(spec.get("closed", False)),
                           "enter": int(spec.get("enter", 1)), "end": int(spec.get("end", 0)),
                           "over": spec.get("over", "rtl"), "loop": spec.get("loop", [0, 1, 1, "all"])}}
    rebuild(obj); encrypt_ld(obj, out_path); return obj

# ---------- 形状 ----------
def heart_points(lat0, lon0, size=12.0, n=32, alt=30.0, h=4.0, v=2.0, close=True):
    pts = []
    for i in range(n):
        t = 2*math.pi*i/n
        x = 16*math.sin(t)**3
        y = 13*math.cos(t) - 5*math.cos(2*t) - 2*math.cos(3*t) - math.cos(4*t)
        lat, lon = enu_to_latlon(lat0, lon0, x*size, y*size)
        pts.append({"lat": lat, "lon": lon, "alt": alt, "hspeed": h, "vspeed": v})
    if close: pts.append(dict(pts[0]))
    return pts

def polygon_points(txt, alt=30.0, h=4.0, v=2.0):
    out = []
    for seg in txt.split(";"):
        seg = seg.strip()
        if not seg: continue
        a = [float(x) for x in seg.split(",")]
        out.append({"lat": a[0], "lon": a[1], "alt": a[2] if len(a) > 2 else alt,
                    "hspeed": a[3] if len(a) > 3 else h, "vspeed": a[4] if len(a) > 4 else v})
    return out

def summary(obj):
    pts = obj["routeDesign"]["points"]; h = pts[0]
    return {"takeoff": {"lat": h["lat"], "lon": h["lon"], "height": h["height"], "horSpeed": h["horSpeed"], "verSpeed": h["verSpeed"]},
            "waypoints": len(pts) - 1, "missionItems": len(obj["missionItems"]),
            "closed": obj["routeDesign"].get("closed"), "alt": [p["height"] for p in pts[1:]]}

# ---------- CLI ----------
def main():
    ap = argparse.ArgumentParser(description="离线 .ld 航线生成/编辑")
    sp = ap.add_subparsers(dest="cmd", required=True)
    d = sp.add_parser("decode"); d.add_argument("ld"); d.add_argument("--out")
    e = sp.add_parser("encode"); e.add_argument("json"); e.add_argument("out")
    b = sp.add_parser("build"); b.add_argument("spec"); b.add_argument("out")
    v = sp.add_parser("verify"); v.add_argument("ld")
    h = sp.add_parser("heart")
    for k, dv in (("--lat0", None), ("--lon0", None), ("--size", 12.0), ("--n", 32), ("--alt", 30.0), ("--hspeed", 4.0), ("--vspeed", 2.0),
                  ("--h-lat", None), ("--h-lon", None), ("--h-offset", -264.0), ("--h-height", 50.0), ("--h-hspeed", 5.0), ("--h-vspeed", 2.0),
                  ("--takeoff-height", 10.0)):
        h.add_argument(k, type=float if k not in ("--n",) else int, default=dv)
    h.add_argument("--no-close", action="store_true"); h.add_argument("--out", required=True)
    g = sp.add_parser("polygon"); g.add_argument("--points", required=True); g.add_argument("--takeoff", required=True)
    g.add_argument("--alt", type=float, default=30.0); g.add_argument("--hspeed", type=float, default=4.0); g.add_argument("--vspeed", type=float, default=2.0)
    g.add_argument("--closed", action="store_true"); g.add_argument("--out", required=True)
    ed = sp.add_parser("edit"); ed.add_argument("in_ld"); ed.add_argument("out_ld")
    ed.add_argument("--takeoff"); ed.add_argument("--set-point", action="append", default=[])
    ed.add_argument("--alt-all", type=float); ed.add_argument("--hspeed-all", type=float); ed.add_argument("--vspeed-all", type=float)
    ed.add_argument("--closed", choices=["true", "false"])
    a = ap.parse_args()
    if a.cmd == "decode":
        obj = decrypt_ld(a.ld); s = json.dumps(obj, ensure_ascii=False, indent=1)
        if a.out: Path(a.out).write_text(s, encoding="utf-8")
        else: print(s)
    elif a.cmd == "encode":
        encrypt_ld(json.loads(Path(a.json).read_text(encoding="utf-8")), a.out); print("wrote", a.out)
    elif a.cmd == "build":
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8")); obj = build(spec, a.out)
        print(json.dumps(summary(obj), ensure_ascii=False))
    elif a.cmd == "verify":
        obj = decrypt_ld(a.ld); print(json.dumps(summary(obj), ensure_ascii=False))
    elif a.cmd == "heart":
        lat0 = a.lat0 if a.lat0 is not None else 28.5239; lon0 = a.lon0 if a.lon0 is not None else 115.2700
        wps = heart_points(lat0, lon0, a.size, a.n, a.alt, a.hspeed, a.vspeed, not a.no_close)
        if a.h_lat is not None and a.h_lon is not None: hlat, hlon = a.h_lat, a.h_lon
        else: hlat, hlon = enu_to_latlon(lat0, lon0, 0.0, a.h_offset)
        spec = {"takeoff": {"lat": hlat, "lon": hlon, "height": a.h_height, "horSpeed": a.h_hspeed, "verSpeed": a.h_vspeed},
                "waypoints": wps, "takeOffHeight": a.takeoff_height}
        obj = build(spec, a.out); print(json.dumps(summary(obj), ensure_ascii=False))
    elif a.cmd == "polygon":
        t = [float(x) for x in a.takeoff.split(",")]
        H = {"lat": t[0], "lon": t[1], "height": t[2] if len(t) > 2 else 50.0, "horSpeed": t[3] if len(t) > 3 else 5.0, "verSpeed": t[4] if len(t) > 4 else 2.0}
        wps = polygon_points(a.points, a.alt, a.hspeed, a.vspeed)
        obj = build({"takeoff": H, "waypoints": wps, "closed": a.closed}, a.out); print(json.dumps(summary(obj), ensure_ascii=False))
    elif a.cmd == "edit":
        obj = decrypt_ld(a.in_ld); pts = obj["routeDesign"]["points"]
        if a.takeoff:
            t = [float(x) for x in a.takeoff.split(",")]
            pts[0].update({"lat": t[0], "lon": t[1]})
            if len(t) > 2: pts[0]["height"] = t[2]
            if len(t) > 3: pts[0]["horSpeed"] = t[3]
            if len(t) > 4: pts[0]["verSpeed"] = t[4]
        for sp_ in a.set_point:
            for one in sp_.split(";"):
                f = [float(x) for x in one.split(",")]; idx = int(f[0]); w = pts[idx]
                if idx < 1 or idx >= len(pts): raise SystemExit("point index out of range: %d (1..%d)" % (idx, len(pts)-1))
                w["lat"], w["lon"] = f[1], f[2]
                if len(f) > 3: w["height"] = f[3]
                if len(f) > 4: w["horSpeed"] = f[4]
                if len(f) > 5: w["verSpeed"] = f[5]
        for w in pts[1:]:
            if a.alt_all is not None: w["height"] = a.alt_all
            if a.hspeed_all is not None: w["horSpeed"] = a.hspeed_all
            if a.vspeed_all is not None: w["verSpeed"] = a.vspeed_all
        if a.closed: obj["routeDesign"]["closed"] = (a.closed == "true")
        rebuild(obj); encrypt_ld(obj, a.out_ld); print(json.dumps(summary(obj), ensure_ascii=False))

if __name__ == "__main__":
    main()
