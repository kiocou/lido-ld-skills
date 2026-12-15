#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""preview_styles.py — 10 种路线预览图风格，内置指南针(任意基准方向)/比例尺/图例/编号组件。
用法: render(spec, out_path, style="paper", compass="N", wind=None, title=None)
compass 支持: 数值(0..360, 0=正北, 顺时针) 或 N/NE/E/SE/S/SW/SWE/W/NW
"""
import math, random
from pathlib import Path
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except Exception:
    Image = None
SS = 2   # 超采样倍数（抗锯齿）
_RDD = ImageDraw.Draw
def _new(mode, size, color=None):
    return Image.new(mode, (int(size[0]*SS), int(size[1]*SS)), color)
def _vgrad(im, stops):
    W, H = im.size; rows = bytearray()
    for y in range(H):
        t = y/(H-1)*(len(stops)-1); i = min(int(t), len(stops)-2); u = t-i
        c = [int(stops[i][k]*(1-u)+stops[i+1][k]*u) for k in range(3)]
        rows += bytes((c[0], c[1], c[2], 255))*W
    im.frombytes(bytes(rows))
class _PD:
    def __init__(self, im): self.d = _RDD(im); self.k = SS
    def _p(self, p): return (p[0]*self.k, p[1]*self.k)
    def _pts(self, pts): return [(x*self.k, y*self.k) for x, y in pts]
    def _w(self, kw):
        kw = dict(kw)
        if kw.get("width"): kw["width"] = max(1, int(round(kw["width"]*self.k)))
        return kw
    def polygon(self, pts, **kw): return self.d.polygon(self._pts(pts), **self._w(kw))
    def line(self, pts, fill=None, width=1, joint=None):
        return self.d.line(self._pts(pts), fill=fill, width=max(1,int(round(width*self.k))), joint=joint)
    def ellipse(self, box, **kw): return self.d.ellipse([box[0]*self.k, box[1]*self.k, box[2]*self.k, box[3]*self.k], **self._w(kw))
    def rectangle(self, box, **kw): return self.d.rectangle([box[0]*self.k, box[1]*self.k, box[2]*self.k, box[3]*self.k], **self._w(kw))
    def rounded_rectangle(self, box, radius=0, **kw): return self.d.rounded_rectangle([box[0]*self.k, box[1]*self.k, box[2]*self.k, box[3]*self.k], radius=radius*self.k, **self._w(kw))
    def pieslice(self, box, start=0, end=180, **kw): return self.d.pieslice([box[0]*self.k, box[1]*self.k, box[2]*self.k, box[3]*self.k], start, end, **self._w(kw))
    def point(self, xy, fill=None): return self.d.point(self._p(xy), fill=fill)
    def text(self, xy, txt, fill=None, font=None, **kw): return self.d.text(self._p(xy), txt, fill=fill, font=font, **kw)
    def textbbox(self, xy, txt, font=None, **kw):
        b = self.d.textbbox(self._p(xy), txt, font=font, **kw); return [v/self.k for v in b]

_A = 6378137.0; _F = 1/298.257223563; _E2 = _F * (2 - _F)
def _ecef(lat, lon):
    la, lo = math.radians(lat), math.radians(lon)
    n = _A / math.sqrt(1 - _E2 * math.sin(la)**2)
    return (n*math.cos(la)*math.cos(lo), n*math.cos(la)*math.sin(lo), n*(1-_E2)*math.sin(la))
def _enu(lat, lon, olat, olon):
    x, y, z = _ecef(lat, lon); x0, y0, z0 = _ecef(olat, olon)
    dx, dy, dz = x-x0, y-y0, z-z0
    la, lo = math.radians(olat), math.radians(olon)
    return (-math.sin(lo)*dx + math.cos(lo)*dy,
            -math.sin(la)*math.cos(lo)*dx - math.sin(la)*math.sin(lo)*dy + math.cos(la)*dz)

CMAP = {"N":0,"NE":45,"E":90,"SE":135,"S":180,"SW":225,"SWE":225,"W":270,"NW":315}
def parse_compass(v):
    if v is None: return 0.0, "N"
    if isinstance(v,(int,float)): return float(v)%360, "%.0f" % (float(v)%360)
    s = str(v).strip().upper()
    if s in CMAP: return float(CMAP[s]), s
    try: return float(s)%360, s
    except: return 0.0, "N"

_FONTS = [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\consola.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/System/Library/Fonts/PingFang.ttc"]
def F(size, bold=False):
    for p in _FONTS:
        try: return ImageFont.truetype(p, int(size*SS))
        except Exception: pass
    return ImageFont.load_default()

class Geo:
    """把航点/起飞点算到屏幕；按 compass 基准方向旋转（该方向朝屏幕上方）。"""
    def __init__(self, spec, compass, box):
        self.spec = spec; self.compass = compass; self.box = box
        h = spec["takeoff"]
        self.h = h
        self.en = [_enu(w["lat"], w["lon"], h["lat"], h["lon"]) for w in spec["waypoints"]]
        B = math.radians(compass)
        cb, sb = math.cos(B), math.sin(B)
        self.rot = [(e*cb - n*sb, e*sb + n*cb) for e, n in self.en]
        x0,y0,x1,y1 = box
        pts = self.rot + [(0.0, 0.0)]
        minx=min(p[0] for p in pts); maxx=max(p[0] for p in pts)
        miny=min(p[1] for p in pts); maxy=max(p[1] for p in pts)
        sx=max(maxx-minx,1e-9); sy=max(maxy-miny,1e-9)
        self.k = min((x1-x0)/sx, (y1-y0)/sy) * 0.92
        self.cx=(x0+x1)/2; self.cy=(y0+y1)/2
        self.mx=(minx+maxx)/2; self.my=(miny+maxy)/2
    def M(self, x, y):
        return (self.cx + (x-self.mx)*self.k, self.cy - (y-self.my)*self.k)
    def pt(self, i):
        return self.M(*self.rot[i])
    def H(self):
        return self.M(0.0, 0.0)

def draw_path(d, pts, color, width=3, closed=True, glow=None, bg=None):
    seq = list(pts) + ([pts[0]] if closed and pts else [])
    if glow and bg is not None:
        ov = _new("RGBA", bg.size, (0,0,0,0)); dd = _PD(ov)
        dd.line(seq, fill=glow, width=width*4, joint="curve")
        ov = ov.filter(ImageFilter.GaussianBlur(max(2, width*2)))
        bg.alpha_composite(ov); d = _PD(bg)
    if seq: d.line(seq, fill=color, width=width, joint="curve")
    return d

def draw_pts(d, geo, color, r=4, num_color=None, font=None, start=1, skip=1, ring=None):
    for i, p in enumerate(geo.rot):
        x, y = geo.M(*p)
        if ring:
            d.ellipse([x-r-3,y-r-3,x+r+3,y+r+3], outline=ring, width=2)
        d.ellipse([x-r, y-r, x+r, y+r], fill=color)
        if num_color and font and (i % skip == 0):
            d.text((x+r+3, y-r-4), str(start+i), fill=num_color, font=font)

def draw_H(d, geo, color, label_color=None, r=9, font=None):
    x, y = geo.H()
    d.ellipse([x-r-2,y-r-2,x+r+2,y+r+2], outline=color, width=3)
    d.ellipse([x-3,y-3,x+3,y+3], fill=color)
    if font: d.text((x+r+4, y-r), "H", fill=label_color or color, font=font)

def draw_compass(d, cx, cy, r, compass, color, sub=None, font=None, bg2=None):
    if bg2: d.ellipse([cx-r-6,cy-r-6,cx+r+6,cy+r+6], fill=bg2)
    d.ellipse([cx-r,cy-r,cx+r,cy+r], outline=color, width=2)
    for b in range(0, 360, 45):
        a = math.radians(b - compass)
        x = cx + math.sin(a)*r; y = cy - math.cos(a)*r
        x2 = cx + math.sin(a)*(r-6); y2 = cy - math.cos(a)*(r-6)
        d.line([(x,y),(x2,y2)], fill=color, width=2)
    for lab, b in (("北",0),("东",90),("南",180),("西",270)):
        a = math.radians(b - compass)
        x = cx + math.sin(a)*(r*0.66); y = cy - math.cos(a)*(r*0.66)
        if font:
            bb = d.textbbox((0,0), lab, font=font); d.text((x-(bb[2]-bb[0])/2, y-(bb[3]-bb[1])/2-1), lab, fill=color, font=font)
    a = math.radians(0 - compass)
    x1 = cx + math.sin(a)*(r-12); y1 = cy - math.cos(a)*(r-12)
    d.line([(cx,cy),(x1,y1)], fill=color, width=3)
    d.ellipse([cx-2,cy-2,cx+2,cy+2], fill=color)
    if font and sub:
        bb = d.textbbox((0,0), sub, font=font)
        d.text((cx-(bb[2]-bb[0])/2, cy+r+8), sub, fill=color, font=font)

def draw_scale(d, x, y, k, color, font=None):
    meters = 1000.0 / k if k < 2 else 200.0 / k
    nice = [1,2,5]; e = 10**math.floor(math.log10(max(meters,1)))
    ln = min(nice, key=lambda n: abs(n*e - meters)) * e
    px = ln * k
    px = max(40, min(px, 180))
    d.line([(x,y),(x+px,y)], fill=color, width=3)
    d.line([(x,y-5),(x,y+5)], fill=color, width=2); d.line([(x+px,y-5),(x+px,y+5)], fill=color, width=2)
    lab = ("%.0f 米" % (px/k)) if px/k < 1000 else ("%.1f 千米" % (px/k/1000))
    if font: d.text((x, y+8), lab, fill=color, font=font)

def stats_lines(spec):
    wp = spec["waypoints"]; h = spec["takeoff"]
    alts = sorted({w.get("alt",30) for w in wp})
    return ["航点数: %d%s" % (len(wp), "（闭合）" if spec.get("closed") else ""),
            "高度: " + ", ".join("%g 米" % x for x in alts),
            "起飞点: 纬度 %.6f 经度 %.6f" % (h["lat"], h["lon"]),
            "起飞点高度 %g / 水平 %g / 垂直 %g" % (h.get("height",50), h.get("horSpeed",5), h.get("verSpeed",2))]

# ===================== 风格 =====================
def _save(im, out):
    im.convert("RGB").resize((im.width//SS, im.height//SS), Image.LANCZOS).save(out)
def _title(d, text, xy, font, fill):
    if text: d.text(xy, text, font=font, fill=fill)
def _ratio(k):
    return "比例: 1 像素 = %.2f 米" % (1.0/k)

CN={"N":"正北","NE":"东北","E":"正东","SE":"东南","S":"正南","SW":"西南","SWE":"西南","W":"正西","NW":"西北"}
def _sub(cdeg, clabel): return "基准 %s %.0f°" % (CN.get(clabel, clabel), cdeg)

def _wind_arrow(d, cx, cy, r, cdeg, wind, color, font):
    if wind is None: return
    wd, wl = parse_compass(wind)
    a = math.radians(wd - cdeg)
    ex = cx + math.sin(a)*r*0.78; ey = cy - math.cos(a)*r*0.78
    d.line([(cx,cy),(ex,ey)], fill=color, width=2)
    d.ellipse([ex-3,ey-3,ex+3,ey+3], fill=color)
    if font: d.text((ex+5,ey-5), "风", fill=color, font=font)

def _wrap_glow(base, fn, blur):
    ov = _new("RGBA", base.size, (0,0,0,0))
    fn(_PD(ov))
    base.alpha_composite(ov.filter(ImageFilter.GaussianBlur(max(1.0, blur*SS))))

# 1 paper
def style_paper(spec, out, cdeg, clabel, wind, title):
    W=H=900; geo=Geo(spec, cdeg, (80,140,820,760))
    im=_new("RGBA",(W,H),(250,250,246,255)); d=_PD(im)
    for x in range(0,W,40): d.line([(x,0),(x,H)], fill=(233,233,226,255))
    for y in range(0,H,40): d.line([(0,y),(W,y)], fill=(233,233,226,255))
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    d.line(seq, fill=(31,41,55,255), width=4, joint="curve")
    draw_pts(d, geo, (31,41,55,255), r=4, num_color=(107,114,128,255), font=F(13), skip=1)
    draw_H(d, geo, (37,99,235,255), font=F(15))
    draw_compass(d, 800, 95, 38, cdeg, (17,24,39,255), _sub(cdeg,clabel), F(12))
    _wind_arrow(d, 800, 95, 38, cdeg, wind, (17,24,39,255), F(11))
    draw_scale(d, 80, 855, geo.k, (17,24,39,255), F(13))
    d.text((200, 855), _ratio(geo.k), fill=(17,24,39,255), font=F(13))
    d.text((80, 26), title or "航线", fill=(17,24,39,255), font=F(26))
    for i, s in enumerate(stats_lines(spec)): d.text((80, 62+i*18), s, fill=(75,85,99,255), font=F(13))
    _save(im, out)

# 2 blueprint
def style_blueprint(spec, out, cdeg, clabel, wind, title):
    W=H=900; geo=Geo(spec, cdeg, (90,150,810,750))
    im=_new("RGBA",(W,H),(11,61,145,255)); d=_PD(im)
    for x in range(0,W,36): d.line([(x,0),(x,H)], fill=(30,91,184,255))
    for y in range(0,H,36): d.line([(0,y),(W,y)], fill=(30,91,184,255))
    for x in range(0,W,180): d.line([(x,0),(x,H)], fill=(60,130,230,255), width=1)
    for y in range(0,H,180): d.line([(0,y),(W,y)], fill=(60,130,230,255), width=1)
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    _wrap_glow(im, lambda dd: dd.line(seq, fill=(120,240,255,150), width=10, joint="curve"), 6)
    d=_PD(im); d.line(seq, fill=(225,250,255,255), width=3, joint="curve")
    draw_pts(d, geo, (120,240,255,255), r=3, num_color=(200,240,255,255), font=F(12), skip=2)
    draw_H(d, geo, (255,255,255,255), font=F(14))
    edge_labels(im, geo, spec, color=(220,245,255,255), bg=(8,30,70,200), min_px=55, max_labels=40, fsize=11)
    draw_compass(d, 795, 95, 40, cdeg, (200,235,255,255), _sub(cdeg,clabel), F(12))
    _wind_arrow(d, 795, 95, 40, cdeg, wind, (200,235,255,255), F(11))
    draw_scale(d, 90, 850, geo.k, (200,235,255,255), F(13))
    d.text((230, 850), _ratio(geo.k), fill=(200,235,255,255), font=F(13))
    d.text((90, 22), (title or "ROUTE") + "  //  蓝图", fill=(200,235,255,255), font=F(24))
    for i, s in enumerate(stats_lines(spec)): d.text((90, 62+i*18), s, fill=(170,215,255,255), font=F(13))
    _save(im, out)

# 3 neon
def style_neon(spec, out, cdeg, clabel, wind, title):
    W=H=900; geo=Geo(spec, cdeg, (90,150,810,750))
    im=_new("RGBA",(W,H),(6,10,20,255)); d=_PD(im)
    for i in range(30):
        x=random.randint(0,W); y=random.randint(0,H); d.point((x,y), fill=(120,160,255,120))
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    _wrap_glow(im, lambda dd: dd.line(seq, fill=(255,60,200,180), width=9, joint="curve"), 8)
    d=_PD(im); d.line(seq, fill=(255,120,230,255), width=3, joint="curve")
    for p in [geo.pt(i) for i in range(len(geo.rot))]:
        _wrap_glow(im, lambda dd, p=p: dd.ellipse([p[0]-6,p[1]-6,p[0]+6,p[1]+6], fill=(0,255,230,220)), 4)
    d=_PD(im); draw_pts(d, geo, (0,255,230,255), r=2, num_color=(140,255,250,255), font=F(11), skip=2)
    draw_H(d, geo, (255,230,80,255), font=F(14))
    draw_compass(d, 795, 95, 40, cdeg, (0,255,230,255), _sub(cdeg,clabel), F(12))
    _wind_arrow(d, 795, 95, 40, cdeg, wind, (255,230,80,255), F(11))
    draw_scale(d, 90, 850, geo.k, (255,230,80,255), F(13))
    d.text((230, 850), _ratio(geo.k), fill=(255,230,80,255), font=F(13))
    d.text((90, 22), title or "ROUTE", fill=(255,120,230,255), font=F(26))
    for i, s in enumerate(stats_lines(spec)): d.text((90, 62+i*18), s, fill=(150,200,255,255), font=F(13))
    _save(im, out)

# 4 sunset
def style_sunset(spec, out, cdeg, clabel, wind, title):
    W=H=900; geo=Geo(spec, cdeg, (85,150,815,745))
    top=(255,158,109); mid=(255,92,138); bot=(107,63,160)
    im=_new("RGBA",(W,H)); _vgrad(im, (top, mid, bot))
    d=_PD(im)
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    d.line([(x+2,y+2) for x,y in seq], fill=(60,20,60,120), width=5, joint="curve")
    d.line(seq, fill=(255,255,255,255), width=4, joint="curve")
    draw_pts(d, geo, (255,255,255,255), r=4, num_color=(255,255,255,230), font=F(12), skip=2)
    draw_H(d, geo, (255,255,255,255), font=F(15))
    draw_compass(d, 800, 95, 38, cdeg, (255,255,255,255), _sub(cdeg,clabel), F(12))
    _wind_arrow(d, 800, 95, 38, cdeg, wind, (255,255,255,255), F(11))
    draw_scale(d, 85, 855, geo.k, (255,255,255,255), F(13))
    d.text((225, 855), _ratio(geo.k), fill=(255,255,255,255), font=F(13))
    d.text((85, 22), title or "ROUTE", fill=(255,255,255,255), font=F(28))
    for i, s in enumerate(stats_lines(spec)): d.text((85, 64+i*18), s, fill=(255,255,255,235), font=F(13))
    _save(im, out)

# 5 topo
def style_topo(spec, out, cdeg, clabel, wind, title):
    W=H=900; geo=Geo(spec, cdeg, (90,150,810,750))
    im=_new("RGBA",(W,H),(243,234,215,255)); d=_PD(im)
    for i in range(1, 15):
        rr = i*45
        pts=[]
        for k in range(72):
            a=2*math.pi*k/72; r2=rr*(1+0.08*math.sin(3*a+i)+0.05*math.sin(5*a))
            pts.append((450+math.cos(a)*r2, 460+math.sin(a)*r2*0.85))
        d.line(pts+[pts[0]], fill=(221,203,168,255), width=1)
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    d.line([(x+1,y+1) for x,y in seq], fill=(120,80,40,110), width=5, joint="curve")
    d.line(seq, fill=(180,83,9,255), width=4, joint="curve")
    draw_pts(d, geo, (124,45,18,255), r=4, num_color=(124,45,18,255), font=F(12), skip=2)
    draw_H(d, geo, (22,101,52,255), font=F(15))
    draw_compass(d, 795, 95, 40, cdeg, (63,98,18,255), _sub(cdeg,clabel), F(12))
    _wind_arrow(d, 795, 95, 40, cdeg, wind, (63,98,18,255), F(11))
    draw_scale(d, 90, 850, geo.k, (63,55,40,255), F(13))
    d.text((230, 850), _ratio(geo.k), fill=(63,55,40,255), font=F(13))
    d.text((90, 22), title or "ROUTE", fill=(63,45,20,255), font=F(26))
    for i, s in enumerate(stats_lines(spec)): d.text((90, 62+i*18), s, fill=(90,70,45,255), font=F(13))
    _save(im, out)

# 6 radar
def style_radar(spec, out, cdeg, clabel, wind, title):
    W=H=900; geo=Geo(spec, cdeg, (120,140,780,740))
    im=_new("RGBA",(W,H),(4,22,13,255)); d=_PD(im)
    cx,cy=geo.H()
    for r in range(60, 460, 50): d.ellipse([cx-r,cy-r,cx+r,cy+r], outline=(20,90,60,255))
    d.line([(cx-460,cy),(cx+460,cy)], fill=(16,70,45,255)); d.line([(cx,cy-460),(cx,cy+460)], fill=(16,70,45,255))
    d.pieslice([cx-450,cy-450,cx+450,cy+450], start=0, end=50, fill=(20,110,70,255))
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    _wrap_glow(im, lambda dd: dd.line(seq, fill=(60,255,130,160), width=8, joint="curve"), 6)
    d=_PD(im); d.line(seq, fill=(120,255,170,255), width=2, joint="curve")
    draw_pts(d, geo, (160,255,190,255), r=3, num_color=(120,220,150,255), font=F(11), skip=2)
    draw_H(d, geo, (255,255,120,255), font=F(14))
    draw_compass(d, 795, 95, 38, cdeg, (140,255,180,255), _sub(cdeg,clabel), F(12))
    _wind_arrow(d, 795, 95, 38, cdeg, wind, (255,255,120,255), F(11))
    draw_scale(d, 90, 850, geo.k, (140,255,180,255), F(13))
    d.text((230, 850), _ratio(geo.k), fill=(140,255,180,255), font=F(13))
    d.text((90, 22), (title or "ROUTE") + "  雷达", fill=(140,255,180,255), font=F(24))
    for i, s in enumerate(stats_lines(spec)): d.text((90, 60+i*18), s, fill=(90,190,130,255), font=F(13))
    _save(im, out)

# 7 chalk
def style_chalk(spec, out, cdeg, clabel, wind, title):
    W=H=900; geo=Geo(spec, cdeg, (90,150,810,750))
    im=_new("RGBA",(W,H),(38,50,48,255)); d=_PD(im)
    random.seed(7)
    for _ in range(2600):
        x=random.randint(0,W-1); y=random.randint(0,H-1); d.point((x,y), fill=(70,85,82,255))
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    jit=[(x+random.uniform(-1.2,1.2), y+random.uniform(-1.2,1.2)) for x,y in seq]
    d.line(jit, fill=(245,245,240,255), width=4, joint="curve")
    draw_pts(d, geo, (245,245,240,255), r=4, num_color=(230,230,220,255), font=F(12), skip=2)
    draw_H(d, geo, (255,230,120,255), font=F(15))
    draw_compass(d, 795, 95, 40, cdeg, (240,240,230,255), _sub(cdeg,clabel), F(12))
    _wind_arrow(d, 795, 95, 40, cdeg, wind, (255,230,120,255), F(11))
    draw_scale(d, 90, 850, geo.k, (240,240,230,255), F(13))
    d.text((230, 850), _ratio(geo.k), fill=(240,240,230,255), font=F(13))
    d.text((90, 22), title or "ROUTE", fill=(245,245,240,255), font=F(26))
    for i, s in enumerate(stats_lines(spec)): d.text((90, 62+i*18), s, fill=(215,220,215,255), font=F(13))
    _save(im, out)

# 8 glass
def style_glass(spec, out, cdeg, clabel, wind, title):
    W=H=900; geo=Geo(spec, cdeg, (85,140,815,720))
    im=_new("RGBA",(W,H)); _vgrad(im, ((233,213,255),(186,230,253)))
    ov=_new("RGBA",(W,H),(0,0,0,0)); oo=_PD(ov)
    oo.ellipse([-120,520,420,1000], fill=(129,140,248,120)); oo.ellipse([580,-80,1050,360], fill=(56,189,248,110)); oo.ellipse([600,560,1050,980], fill=(244,114,182,90))
    im.alpha_composite(ov.filter(ImageFilter.GaussianBlur(70*SS))); d=_PD(im)
    d.rounded_rectangle([60,70,840,830], radius=28, fill=(255,255,255,160), outline=(255,255,255,220), width=2)
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    d.line(seq, fill=(79,70,229,255), width=4, joint="curve")
    draw_pts(d, geo, (79,70,229,255), r=4, num_color=(67,56,202,255), font=F(12), skip=2)
    draw_H(d, geo, (219,39,119,255), font=F(15))
    draw_compass(d, 775, 135, 34, cdeg, (30,41,59,255), _sub(cdeg,clabel), F(11))
    _wind_arrow(d, 775, 135, 34, cdeg, wind, (30,41,59,255), F(11))
    d.text((88, 88), title or "ROUTE", fill=(30,41,59,255), font=F(28))
    for i, s in enumerate(stats_lines(spec)): d.text((88, 130+i*18), s, fill=(51,65,85,255), font=F(13))
    draw_scale(d, 90, 800, geo.k, (30,41,59,255), F(13))
    d.text((230, 800), _ratio(geo.k), fill=(30,41,59,255), font=F(13))
    _save(im, out)

# 9 aero
def style_aero(spec, out, cdeg, clabel, wind, title):
    W=H=900; geo=Geo(spec, cdeg, (85,150,810,730))
    im=_new("RGBA",(W,H),(244,239,225,255)); d=_PD(im)
    for x in range(0,W,50): d.line([(x,0),(x,H)], fill=(225,219,200,255))
    for y in range(0,H,50): d.line([(0,y),(W,y)], fill=(225,219,200,255))
    for r in (95,190,290): d.ellipse([450-r,430-r,450+r,430+r], outline=(196,60,120,255), width=1)
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    d.line(seq, fill=(25,25,30,255), width=3, joint="curve")
    for i, p in enumerate(geo.rot):
        x,y=geo.M(*p); d.ellipse([x-4,y-4,x+4,y+4], fill=(25,25,30,255))
        if i%1==0: d.text((x+6,y-14), "%d:%g" % (i+1, spec["waypoints"][i].get("alt",30)), fill=(25,25,30,255), font=F(11))
    draw_H(d, geo, (20,80,160,255), font=F(14))
    draw_compass(d, 780, 110, 46, cdeg, (25,25,30,255), _sub(cdeg,clabel), F(12))
    _wind_arrow(d, 780, 110, 46, cdeg, wind, (196,60,120,255), F(11))
    draw_scale(d, 85, 840, geo.k, (25,25,30,255), F(13))
    d.text((230, 840), _ratio(geo.k), fill=(25,25,30,255), font=F(13))
    d.text((85, 22), (title or "ROUTE") + "  航图", fill=(25,25,30,255), font=F(24))
    for i, s in enumerate(stats_lines(spec)): d.text((85, 60+i*18), s, fill=(60,55,45,255), font=F(13))
    _save(im, out)

# 10 poster
def style_poster(spec, out, cdeg, clabel, wind, title):
    W=H=900; geo=Geo(spec, cdeg, (70,170,830,730))
    im=_new("RGBA",(W,H),(255,221,0,255)); d=_PD(im)
    d.rectangle([0,0,24,H], fill=(17,17,17,255)); d.rectangle([0,0,W,24], fill=(17,17,17,255))
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    d.line(seq, fill=(17,17,17,255), width=8, joint="curve")
    for i, p in enumerate(geo.rot):
        x,y=geo.M(*p); d.ellipse([x-6,y-6,x+6,y+6], fill=(225,29,72,255), outline=(17,17,17,255), width=2)
        if i%2==0: d.text((x+7,y-18), str(i+1), fill=(17,17,17,255), font=F(14))
    draw_H(d, geo, (17,17,17,255), font=F(18), r=11)
    draw_compass(d, 800, 110, 46, cdeg, (17,17,17,255), _sub(cdeg,clabel), F(12))
    _wind_arrow(d, 800, 110, 46, cdeg, wind, (225,29,72,255), F(11))
    draw_scale(d, 70, 850, geo.k, (17,17,17,255), F(14))
    d.text((230, 850), _ratio(geo.k), fill=(17,17,17,255), font=F(14))
    d.text((70, 40), (title or "ROUTE").upper(), fill=(17,17,17,255), font=F(46))
    for i, s in enumerate(stats_lines(spec)): d.text((70, 104+i*18), s, fill=(17,17,17,255), font=F(14))
    _save(im, out)


# ===== 分段距离标签 & 报告卡片风格 =====
def _rot_label(im, cx, cy, text, font, fill=(255,255,255,255), bg=(0,0,0,160), angle=0.0):
    k=SS
    tmp=ImageDraw.Draw(im)
    bb=tmp.textbbox((0,0), text, font=font)
    tw=int(bb[2]-bb[0]+12*k); th=int(bb[3]-bb[1]+8*k)
    lab=Image.new("RGBA",(max(tw,1),max(th,1)),bg)
    dl=ImageDraw.Draw(lab); dl.text((tw/2,th/2),text,font=font,fill=fill,anchor="mm")
    if angle>90: angle-=180
    elif angle<-90: angle+=180
    rl=lab.rotate(angle, expand=1, resample=Image.BICUBIC)
    im.alpha_composite(rl,(int(cx*k-rl.width/2), int(cy*k-rl.height/2)))
    return tw, th

def edge_labels(im, geo, spec, color=(255,255,255,255), bg=(0,30,70,190), min_px=55, max_labels=48, fsize=12):
    pts=list(geo.rot); n=len(pts)
    if n<2: return
    segs=[(i,(i+1)%n) for i in range(n)] if spec.get("closed") else [(i,i+1) for i in range(n-1)]
    font=F(fsize); placed=[]; cnt=0
    for a,b in segs:
        if cnt>=max_labels: break
        sa=geo.M(*pts[a]); sb=geo.M(*pts[b])
        if math.hypot(sb[0]-sa[0], sb[1]-sa[1]) < min_px: continue
        e1=pts[b][0]-pts[a][0]; n1=pts[b][1]-pts[a][1]
        L=math.hypot(e1,n1); br=math.degrees(math.atan2(e1,n1))%360
        cx=(sa[0]+sb[0])/2; cy=(sa[1]+sb[1])/2
        if any(abs(cx-p[0])<p[2]/SS*0.62 and abs(cy-p[1])<p[3]/SS*0.62 for p in placed): continue
        ang=-math.degrees(math.atan2(sb[1]-sa[1], sb[0]-sa[0]))
        w,h=_rot_label(im,cx,cy,"%g米·%d°"%(round(L,1),round(br)),font,color,bg,ang)
        placed.append((cx,cy,w,h)); cnt+=1

def _dash(d, p, q, color, width=3, dash=8, gap=6):
    x1,y1=p; x2,y2=q; L=math.hypot(x2-x1,y2-y1)
    if L<=0: return
    ux=(x2-x1)/L; uy=(y2-y1)/L; t=0.0
    while t<L:
        t2=min(t+dash,L)
        d.line([(x1+ux*t,y1+uy*t),(x1+ux*t2,y1+uy*t2)], fill=color, width=width)
        t=t2+gap

def _turn_cn(t):
    return {"cooperation":"协调转弯","noCooperation":"停止转弯","loiterCooperation":"定点转弯"}.get(str(t), str(t))

def style_report(spec, out, cdeg, clabel, wind, title):
    W,H=1400,1000
    im=_new("RGBA",(W,H),(236,241,237,255)); d=_PD(im)
    # 头部
    d.text((64,40),"航线预览", fill=(47,107,95,255), font=F(15))
    d.text((64,64), title or "航线", fill=(24,44,38,255), font=F(34))
    d.text((970,70),"平面几何练习 · X向东，Y向北", fill=(100,118,108,255), font=F(15))
    # 卡片
    d.rounded_rectangle([40,140,830,830], radius=22, fill=(255,255,255,255))
    d.rounded_rectangle([850,140,1360,830], radius=22, fill=(255,255,255,255))
    # 地图网格
    for gx in range(90,800,55): d.line([(gx,200),(gx,790)], fill=(236,242,237,255))
    for gy in range(200,790,55): d.line([(90,gy),(800,gy)], fill=(236,242,237,255))
    geo=Geo(spec, cdeg, (110,250,760,740))
    col=(47,107,95,255); acc=(169,86,30,255)
    seq=[geo.pt(i) for i in range(len(geo.rot))]+([geo.pt(0)] if spec.get("closed") and geo.rot else [])
    d.line(seq, fill=col, width=5, joint="curve")
    edge_labels(im, geo, spec, color=(30,60,50,255), bg=(255,255,255,225), min_px=70, max_labels=20, fsize=11)
    for i in range(len(geo.rot)):
        x,y=geo.pt(i)
        d.ellipse([x-15,y-15,x+15,y+15], fill=col)
        d.text((x,y), str(i+1), fill=(255,255,255,255), font=F(16), anchor="mm")
    # 起飞点 H 与虚线
    if geo.rot:
        p1=geo.pt(0); hp=geo.H()
        _dash(d, hp, p1, acc, width=3)
        e,n=geo.en[0]; L=math.hypot(e,n); br=math.degrees(math.atan2(e,n))%360
        mx=(hp[0]+p1[0])/2; my=(hp[1]+p1[1])/2
        ang=-math.degrees(math.atan2(p1[1]-hp[1], p1[0]-hp[0]))
        _rot_label(im, mx, my, "%g米·%d°"%(round(L,1),round(br)), F(11), (120,60,10,255), (255,255,255,225), ang)
    hx,hy=geo.H()
    d.ellipse([hx-17,hy-17,hx+17,hy+17], fill=acc)
    d.text((hx,hy), "H", fill=(255,255,255,255), font=F(17), anchor="mm")
    d.text((hx-8,hy-44), "起飞点", fill=acc, font=F(14))
    # 指北箭
    ax,ay=100,215
    d.line([(ax,ay),(ax,ay-40)], fill=(60,80,70,255), width=3)
    d.polygon([(ax-9,ay-34),(ax+9,ay-34),(ax,ay-58)], fill=(60,80,70,255))
    d.text((ax-14,ay-82), "北", fill=(60,80,70,255), font=F(16))
    # 比例尺
    draw_scale(d, 100, 790, geo.k, (40,60,52,255), F(13))
    # 图例
    _dash(d, (430,792), (490,792), acc, width=3, dash=8, gap=5)
    d.text((500,784), "起飞点至首点", fill=(60,80,70,255), font=F(13))
    d.line([(640,792),(700,792)], fill=col, width=4)
    d.text((710,784), ("闭合航线" if spec.get("closed") else "航线"), fill=(60,80,70,255), font=F(13))
    # 右侧坐标核对
    d.text((880,158), "坐标核对", fill=(30,48,42,255), font=F(24))
    d.text((1200,166), "单位: 米", fill=(100,118,108,255), font=F(13))
    d.line([(880,206),(1330,206)], fill=(222,232,226,255), width=2)
    d.text((880,218), "点位", fill=(100,118,108,255), font=F(14))
    d.text((1010,218), "X (东)", fill=(100,118,108,255), font=F(14))
    d.text((1180,218), "Y (北)", fill=(100,118,108,255), font=F(14))
    rows=[("H",0.0,0.0)]+[(str(i+1),e,n) for i,(e,n) in enumerate(geo.en)]
    maxrows=8; yy=252
    for i,(nm,e,n) in enumerate(rows[:maxrows]):
        c=acc if nm=="H" else (40,60,55,255)
        d.text((880,yy), nm, fill=c, font=F(16))
        d.text((1010,yy), "%.4f"%e, fill=c, font=F(16))
        d.text((1180,yy), "%.4f"%n, fill=c, font=F(16))
        yy+=31
    if len(rows)>maxrows:
        d.text((880,yy), "… 共 %d 个点" % len(rows), fill=(110,120,112,255), font=F(13))
    h=spec["takeoff"]
    d.text((880,570), "H 的题设经纬度", fill=(30,48,42,255), font=F(16))
    d.text((880,598), "东经 %.4f° 北纬 %.4f°"%(h["lon"],h["lat"]), fill=(45,65,58,255), font=F(15))
    d.text((880,650), "方向与闭合", fill=(30,48,42,255), font=F(16))
    lines=[]
    if geo.en:
        e,n=geo.en[0]; L=math.hypot(e,n); br=math.degrees(math.atan2(e,n))%360
        lines.append("H→1 方位 %.0f° 距离 %g 米（反向 %s）" % (br, round(L,1), _sub(cdeg, clabel)))
    if len(geo.en)>1:
        e=geo.en[1][0]-geo.en[0][0]; n=geo.en[1][1]-geo.en[0][1]
        lines.append("1→2 航向 %.0f°" % (math.degrees(math.atan2(e,n))%360))
    lines.append("闭合方式: %s" % ("按 1→2→…→1 闭合" if spec.get("closed") else "不闭合"))
    for i,s in enumerate(lines): d.text((880,682+i*26), s, fill=(45,65,58,255), font=F(14))
    # 底部题面条件
    w0=spec["waypoints"][0] if spec.get("waypoints") else {}
    cond="高度 %g 米 · 水平 %g 米/秒 · 垂直 %g 米/秒 · %s · 各点停留 %g 秒 · %s" % (
        w0.get("alt",30), w0.get("hspeed",4), w0.get("vspeed",2), _turn_cn(w0.get("turn","cooperation")),
        w0.get("delay",0), "闭合" if spec.get("closed") else "不闭合")
    d.rounded_rectangle([40,860,1360,930], radius=14, fill=(255,255,255,255))
    d.text((64,882), "题面条件", fill=(47,107,95,255), font=F(16))
    d.text((160,882), cond, fill=(45,65,58,255), font=F(15))
    d.text((64,954), "方位角由正北顺时针量取。图为平面示意，非实际地理地图。", fill=(120,132,124,255), font=F(13))
    d.text((1180,954), "航线预览示意图", fill=(120,132,124,255), font=F(13))
    _save(im, out)

STYLES = ["report","paper","blueprint","neon","sunset","topo","radar","chalk","glass","aero","poster"]
_BY = {"report":style_report,"paper":style_paper,"blueprint":style_blueprint,"neon":style_neon,"sunset":style_sunset,"topo":style_topo,
       "radar":style_radar,"chalk":style_chalk,"glass":style_glass,"aero":style_aero,"poster":style_poster}

def render(spec, out, style="paper", compass="N", wind=None, title=None):
    if Image is None: raise SystemExit("需要 Pillow: python -m pip install pillow")
    import random as _r; _r.seed(1234)
    cdeg, clabel = parse_compass(compass)
    if style not in _BY: raise SystemExit("unknown style %s; choose: %s" % (style, ", ".join(STYLES)))
    _BY[style](spec, out, cdeg, clabel, wind, title)
    return out