---
name: ld-route-offline
description: 离线课堂路线预览、用户原版 .ld 的无损重导与受限的本地生成；本地读回不代表凌动导入通过。支持模板 shapes：heart/circle/square/triangle/star/line/任意航点，生成预览图确认后再输出 .ld；起飞点 H 与每个航点的高度/速度/经纬度都可调；支持解码/编码/编辑 .ld。当用户说“画路线/生成 .ld/爱心航线/设置起飞点/调节航点/预览航线”时使用。
license: MIT
compatibility: "Python 3.9+；pip install pycryptodome pillow。纯离线。"
metadata:
  version: "2.0.0"
---

# ld-route-offline — 离线 .ld 路线生成器

**规范文档（模型分级/防失效计划/使用说明）：**[USAGE_GUIDELINES.md](USAGE_GUIDELINES.md)

**必读：**先看[智能体使用规范](references/agent-guidelines.md)。按确认输入、同源预览、离线核验和凌动实导分层交付，缺关键参数时不要猜。

## 先判断是哪类文件任务
- 同一原版路线、同样设置：按[兼容性与验收](references/compatibility-evidence.md)保存新文件并逐项对照，不经几何重建删掉原版记录。
- 原版三点图只改定点停留：有同一原版闭合、不循环、三个点已是定点且停留同值的模板时，可用固定停留模板入口；范围及命令见[兼容性与验收](references/compatibility-evidence.md)。此入口不切换转弯模式，不改 H、航点或终止设置。
- 新图形或其他改参数：不套用原件任务记录；只交付已核对范围并标明实际验收层级。未证实的闭合、定点停留、循环与分段不能称为可导入。

## 新路线预览流程（必须按顺序执行）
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
  --set-point "1,28.5203,115.2688,35,5,3" --alt-all 30 --hspeed-all 4 --vspeed-all 2 --closed false

# 4) 解码 / 编码 / 校验 / 模板列表
python scripts/ld_route.py decode in.ld --out out.json
python scripts/ld_route.py encode in.json out.ld
python scripts/ld_route.py verify out.ld
python scripts/ld_route.py templates
```

## 预设模板 templates/
`heart` `circle` `square` `triangle` `star` `line`（字段：shape,size,n,alt,hspeed,vspeed,closed,h_below）。`--template <name>` 自动套用默认值，再用命令行参数覆盖。


## 预览样式（10种，均内置指南针/比例尺/图例/编号）
- **全套原生高级设置均已对照 47 份凌动原版样本补齐并经实机回灌验证**：
  - **单点发射顺序**：`3×178 速度(param3=-2.0)` → `[16 零坐标 定点爬升]` → `[115 航线朝向 param2=60]` → `[第4条 178 转弯(0定点/1不转/2自适应)]` → `16 航点` → `[115 停留朝向 param2=65]` → `[93 停留(有停留朝向时为 delay+3.0s)]`；
  - **循环（`--loop`）**：`[次数, 起点, 终点, 'all'|'partial']`（1–99 次，无限循环=50），在循环结束点后插入 `177(起点任务索引, 次数)` + `16(0,0,0)`；
  - **起始/结束（`--enter / --end / --over`）**：`enter != 1` 时在索引 1 插 `177(目标起点任务索引, 1)`；`over='loiter'` 末尾用 `19(param1=600, x/y/z=H)`；`end > 0` 末尾用 `3×178 + 21(降落于第 end 点) + 112(param1=0.01*end)`。
- `plan` 成功时才发布配套 JSON 和 PNG；已有文件不会被覆盖。重做请换两个新文件名，PNG 名须以 `.png` 结尾。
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
- **坐标 DMS**：`--h-dms "115°16'02\"E,28°31'32\"N"`。带 N/S/E/W 时按方向识别，不限顺序；无方向后缀的十进制度用「纬度,经度」。H 要独立指定，航点从 1 开始。
- **航向角**：`--heading 145 --heading-edge 1-2` 把 ①→② 方位对齐到 145°（任意边用 `i-j`）。
- **H 相对某点**：`--h-rel "1,ES,80"`（H 在①的 ES 方向 80m）；方向支持 N/NE/E/SE/S/SW/SWE/W/NW 及“南偏东15°”这种写法。
- **高度**：`--alt 30` 全部，或 `--alts 20,25,30,20` 逐点；H 高 `--h-height`。
- **停留**：`--delay 2`（秒，支持小数如 `0.5`/`2.5` 与大值如 `10`，写进每航点 require.delay）。
- **转弯**：`--turn 停止转弯` / `协调转弯` / `定点转弯` / `自适应协调转弯` / `不转弯`（全部 5 种已实证）。
- **爬升方式**：`--climb 协调爬升|定点爬升`（`edit` 用 `--climb-all`）。
- **朝向**：`--flight-yaw 90`（航线朝向）、`--stop-yaw 65`（停留朝向，自动叠加 3s 转向缓冲）；`edit` 用 `--flight-yaw-all` / `--stop-yaw-all`（传 `不指定` 可清除）。
- **循环**：`--loop 2`（全部 2 次）、`--loop 无限`（无限循环=50）、`--loop 3,2,4`（部分循环 2→4 共 3 次）、`--loop 不循环`。
- **起始与结束**：`--over 返航|就地悬停`、`--enter 0..N`（起始点）、`--end 0..N`（返航点）。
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