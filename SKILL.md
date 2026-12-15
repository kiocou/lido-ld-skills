---
name: ld-route-offline
description: 纯离线生成/编辑凌动地面站 .ld 航线文件（AES-256-SIC 加密容器，无需启动地面站）。支持任意航点/多边形/爱心曲线生成 .ld，设置与调节起飞点 H 的经纬度/高度/速度，逐点调节高度、水平/垂直速度、闭环开关；还能把 .ld 解码为明文 JSON 再编码回去。当用户说“画航线/生成 .ld/爱心航线/设置起飞点/调节航点/离线生成路线文件”时使用。
license: MIT
compatibility: "Python 3.9+，需 pycryptodome。纯离线，不需地面站/联网。"
metadata:
  version: "1.0.0"
  format: "0024 + base64(IV16) + base64(AES-256-SIC(CTR)/PKCS7(JSON))"
---

# 离线 .ld 航线生成器

不启动地面站，直接离线产出可导入凌动地面站的 `.ld`。  
核心脚本：`scripts/ld_route.py`。

## 用法

```bash
# 爱心航线（H 默认在爱心正下方 264m；也可 --h-lat/--h-lon 直接指定 H）
python scripts/ld_route.py heart --lat0 28.5239 --lon0 115.2700 --size 12 --n 32 \
  --alt 30 --hspeed 4 --vspeed 2 --h-offset -264 --out heart.ld

# 指定 H 经纬度
python scripts/ld_route.py heart --lat0 28.5239 --lon0 115.2700 --h-lat 28.521 --h-lon 115.272 --out heart.ld

# 多边形/任意航点："lat,lon,alt,hspeed,vspeed;..."；--takeoff "lat,lon,height,horSpeed,verSpeed"
python scripts/ld_route.py polygon --takeoff 28.5215,115.27 \
  --points "28.5203,115.2688,30,4,2;28.5196,115.2718,30,4,2;28.5215,115.2739,30,4,2" --closed --out poly.ld

# build: 直接给 spec.json {takeoff:{lat,lon,height,horSpeed,verSpeed}, waypoints:[{lat,lon,alt,hspeed,vspeed}...], closed, ...}
python scripts/ld_route.py build spec.json out.ld

# 解码 .ld -> JSON / 把 JSON 编码回 .ld / 校验
python scripts/ld_route.py decode in.ld out.json
python scripts/ld_route.py encode in.json out.ld
python scripts/ld_route.py verify out.ld

# 改现有 .ld：换 H 经纬度（可选高度/速度）、逐点改（1-based 航点序号，不含 H）、统一改高度/速度、闭环
python scripts/ld_route.py edit in.ld out.ld --takeoff 28.521,115.272,50,5,2 \
  --set-point "1,28.5203,115.2688,35,5,3" --alt-all 30 --hspeed-all 4 --vspeed-all 2 --closed true
```

## 格式
- 容器：`0024` + base64(16字节 IV) + base64(密文)
- 密文：AES-256（key = 32 字节 ASCII）+ SIC(CTR, nonce 空, 计数器初值 = IV) + PKCS7
- 明文：JSON，顶层 `cTakeOffHeight / missionItems / routeDesign`；routeDesign 含 `points`（points[0]=起飞点 H）、`geometry`（WGS84-ENU）、`missionSequence`、`closed / enter / end / over / loop`
- missionItems：H 导航点(16) + 每个航点 3 个速度项(178)+导航点(16) + 末尾 RTL(20)
- 任意点可调：`lat/lon/height/horSpeed/verSpeed`；H 也一样
