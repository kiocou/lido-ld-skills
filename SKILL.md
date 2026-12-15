---
name: ld-route-offline
description: 纯离线生成/编辑凌动地面站 .ld 路线（无需地面站/联网）。支持模板 shapes：heart/circle/square/triangle/star/line/任意航点，生成预览图确认后再输出 .ld；起飞点 H 与每个航点的高度/速度/经纬度都可调；支持解码/编码/编辑 .ld。当用户说“画路线/生成 .ld/爱心航线/设置起飞点/调节航点/预览航线”时使用。
license: MIT
compatibility: "Python 3.9+；pip install pycryptodome pillow。纯离线。"
metadata:
  version: "2.0.0"
---

# ld-route-offline — 离线 .ld 路线生成器

## 标准流程（必须按顺序执行）
1. **先画预览图**：`plan` 生成 PNG（+ spec JSON），把 PNG 发给用户看。
2. **等用户确认**路线是否可行（未确认绝不 make）。
3. **问用户**：继续生成 `.ld`，还是重新修改参数？
4. 用户确认后才 `make` 输出 `.ld`。

依赖检查：`python scripts/ld_route.py doctor`；安装：`python -m pip install pycryptodome pillow`。

## 命令
```bash
# 1) 预览：模板 heart（templates/*.json），可覆盖任意参数
python scripts/ld_route.py plan --template heart --lat 28.5239 --lon 115.27 \
  --spec route.spec.json --preview preview.png
# 参数（都可选）：--size 12 --n 32 --alt 30 --hspeed 4 --vspeed 2 --closed true
#   起飞点：--h-lat 28.521 --h-lon 115.272 或 --h-below 60（在最低点下方多少米）
#   --h-height 50 --h-hspeed 5 --h-vspeed 2 --takeoff-height 10
#   --shape circle|square|triangle|star|line|heart

# 2) 用户确认后出 .ld
python scripts/ld_route.py make route.spec.json out.ld --preview out.png

# 3) 修改
python scripts/ld_route.py edit in.ld out.ld --takeoff 28.521,115.272,50,5,2 \
  --set-point "1,28.5203,115.2688,35,5,3" --alt-all 30 --hspeed-all 4 --vspeed-all 2 --closed true

# 4) 解码 / 编码 / 校验 / 模板列表
python scripts/ld_route.py decode in.ld out.json
python scripts/ld_route.py encode in.json out.ld
python scripts/ld_route.py verify out.ld
python scripts/ld_route.py templates
```

## 预设模板 templates/
`heart` `circle` `square` `triangle` `star` `line`（字段：shape,size,n,alt,hspeed,vspeed,closed,h_below）。`--template <name>` 自动套用默认值，再用命令行参数覆盖。


## 预览样式（10种，均内置指南针/比例尺/图例/编号）
`paper blueprint neon sunset topo radar chalk glass aero poster`；`plan --style <name>`（默认 paper）。
- 指南针：`--compass N|NE|E|SE|S|SW|SWE|W|NW` 或 0-360 数值（0=正北，顺时针）；地图按该基准方向朝上，罗盘标注 REF。
- 风向：`--wind 270`（可选）在罗盘上画 W 箭头。
- 比例：每张图左下角有比例尺 + 文字 “1 px = X m”（实际距离/图像长度换算）。
- 标题：`--title "Heart"`。
```bash
python scripts/ld_route.py plan --template heart --lat 28.5239 --lon 115.27 --style neon \
  --compass SWE --wind 270 --preview preview.png --spec route.spec.json
```
`make route.spec.json out.ld --preview out.png --style paper --compass N`


## 业务参数（对齐练习题/考试题型）
- **坐标 DMS**：`--h-dms "115°16'02\"E,28°31'32\"N"`（或十进制度）。
- **航向角**：`--heading 145 --heading-edge 1-2` 把 ①→② 方位对齐到 145°（任意边用 `i-j`）。
- **H 相对某点**：`--h-rel "1,ES,80"`（H 在①的 ES 方向 80m）；方向支持 N/NE/E/SE/S/SW/SWE/W/NW 及“南偏东15°”这种写法。
- **高度**：`--alt 30` 全部，或 `--alts 20,25,30,20` 逐点；H 高 `--h-height`。
- **停留**：`--delay 2`（秒，写进每航点 require.delay）。
- **转弯**：`--turn 停止转弯` / `--turn 协调转弯` / `--turn 定点转弯`（映射为 noCooperation / cooperation / loiterCooperation）。
- **闭合**：`--closed true|false`。
- 风向 → 航向换算：`python -c "from ld_route import parse_bearing; w=parse_bearing('SW'); print('顺风',(w+180)%360,'逆风',w)"` → 顺风 45°、逆风 225°。把结果给 `--heading`，`--heading-edge` 选对应边（如 "3-2"）。


## 业务增强（练习题版）
- **多段空域绕飞**：`--via "SW,560;SE,330"`（先 SW 560m 再 SE 330m 到①；需提供 H 坐标）。① 自动落在矢量终点。
- **五边形模板 pent5**：题1 的不规则五边形（①②③ 边 60、③④⑤① 边 100、②角 112.89°、④⑤ 90°、①→② 航向 145°），`--template pent5` 直接套用。
- **六边形模板 hexagon**：`--template hexagon --size 300`；配合 `--h-rel "1,344.9,600"` 可还原 H→⑤=H→⑥=300、①位于 H 南偏东15° 的题2布局。
- **蓝图默认风格**：plan/make 默认 `--style blueprint`；预览文字已中文化：北/东/南/西、基准方位、航点数/高度/起飞点、比例（1 像素 = X 米）。


## 新风格 report（默认，参考图卡片版式）
- `--style report`：宽幅卡片（左：地图+指北箭头+比例尺+图例+分段距离标签；右：坐标核对表/X东Y北、H经纬度、方向与闭合；底：题面条件条+说明）。
- **每段显示距离与方位**（标签“长度·方位”，如“100.1米·89°”；自动避让、倒置自动翻转）；blueprint 等风格也带分段距离标签。
- 其余风格仍可用：paper/blueprint/neon/sunset/topo/radar/chalk/glass/aero/poster。

## 格式
- 容器：`0024` + base64(16B IV) + base64(AES-256-SIC(CTR,nonce 空,初值 IV)/PKCS7(JSON))
- 明文 JSON：cTakeOffHeight / missionItems / routeDesign（points[0]=H，geometry WGS84-ENU，closed/loop）
- 编辑规则：`--set-point i,...` 中 i 为 1-based 航点序号（不含 H）