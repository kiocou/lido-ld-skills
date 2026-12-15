# ld-route-offline

纯离线生成 / 编辑 **凌动地面站 (LingDong Ground Station) `.ld`** 航线文件，不启动地面站、不联网。

## 格式
`0024` + base64(16字节 IV) + base64(AES-256-SIC(CTR, nonce 空, 计数器初值 = IV)/PKCS7(JSON))

明文 JSON：
- 顶层 `cTakeOffHeight / missionItems / routeDesign`
- `routeDesign.points[0]` = 起飞点 H，其余 = 航点
- `missionItems`：H 导航点(16) + 每航点 3 个速度项(178)+导航点(16) + 末尾 RTL(20)

## 用法

```bash
# 爱心航线（H 默认在爱心正下方 264m；--h-lat/--h-lon 可直接指定 H 经纬度）
python scripts/ld_route.py heart --lat0 28.5239 --lon0 115.2700 --size 12 --n 32 \
  --alt 30 --hspeed 4 --vspeed 2 --h-offset -264 --out heart.ld

# 任意多边形/航点：--points "lat,lon,alt,hspeed,vspeed;..."；--takeoff "lat,lon,height,horSpeed,verSpeed"
python scripts/ld_route.py polygon --takeoff 28.5215,115.27 \
  --points "28.5203,115.2688,30,4,2;28.5196,115.2718,30,4,2;28.5215,115.2739,30,4,2" --closed --out poly.ld

# build: 直接给 spec.json
python scripts/ld_route.py build spec.json out.ld

# 解码 / 编码 / 校验
python scripts/ld_route.py decode in.ld out.json
python scripts/ld_route.py encode in.json out.ld
python scripts/ld_route.py verify out.ld

# 改现有 .ld：H 经纬度(可选高度/速度)、逐点调节(1-based 航点序号，不含 H)、统一改高度/速度、闭环
python scripts/ld_route.py edit in.ld out.ld --takeoff 28.521,115.272,50,5,2 \
  --set-point "1,28.5203,115.2688,35,5,3" --alt-all 30 --hspeed-all 4 --vspeed-all 2 --closed true
```

## 依赖
Python 3.9+ 与 `pycryptodome`：`pip install pycryptodome`

## 作为 DSH Skill 使用
把本仓目录放进 DSH 的 skills 目录（如 `~/.dsh/skills/ld-route-offline`），其中 `SKILL.md` 会被智能体自动发现。

License: MIT
