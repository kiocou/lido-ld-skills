> 规范文档（模型分级 · 防失效计划 · 使用说明）：[USAGE_GUIDELINES.md](USAGE_GUIDELINES.md)

# lido-ld-skills

纯离线生成 / 编辑 **凌动地面站 (LingDong Ground Station) `.ld`** 航线文件，限离线课堂。本地读回不代表凌动实导；见[兼容性与验收](references/compatibility-evidence.md)。

## 流程（智能体）
1. `plan` 生成预览 PNG（+ spec.json）给用户看；
2. 用户确认路线是否可行；
3. 问用户：继续生成 `.ld` 还是修改？
4. 确认后 `make` 输出 `.ld`。

## 快速开始
```bash
python -m pip install -r requirements.txt
python scripts/ld_route.py doctor
python scripts/ld_route.py templates

python scripts/ld_route.py plan --template heart --lat 28.5239 --lon 115.27 \
  --spec route.spec.json --preview preview.png
python scripts/ld_route.py make route.spec.json out.ld --preview out.png
```

## 模板 templates/
`heart` `circle` `square` `triangle` `star` `line`；`--template <name>` 套用默认值，命令行参数覆盖：
`--size --n --alt --hspeed --vspeed --closed `
起飞点：`--h-lat --h-lon` 或 `--h-below`（最低点下方米数）、`--h-height --h-hspeed --h-vspeed`。

## 预览样式（10 种）
`paper blueprint neon sunset topo radar chalk glass aero poster` — `--style <name>`；`--compass N|SWE|225` 任意基准方向；`--wind 270`；每张图左下角比例尺+「1 px = X m」。

## 其他命令
```bash
python scripts/ld_route.py edit in.ld out.ld --takeoff 28.521,115.272,50,5,2 \
  --set-point "1,28.5203,115.2688,35,5,3" --alt-all 30 --hspeed-all 4 --vspeed-all 2 --closed false
python scripts/ld_route.py decode in.ld --out out.json
python scripts/ld_route.py encode in.json out.ld
python scripts/ld_route.py verify out.ld
```


## 业务参数（对齐练习题/考试题型）
- **坐标 DMS**：`--h-dms "115°16'02\"E,28°31'32\"N"`。带 N/S/E/W 时按方向识别，不限顺序；无方向后缀的十进制度用「纬度,经度」。H 要独立指定，航点从 1 开始。
- **航向角**：`--heading 145 --heading-edge 1-2` 把 ①→② 方位对齐到 145°（任意边用 `i-j`）。
- **H 相对某点**：`--h-rel "1,ES,80"`（H 在①的 ES 方向 80m）；方向支持 N/NE/E/SE/S/SW/SWE/W/NW 及“南偏东15°”这种写法。
- **高度**：`--alt 30` 全部，或 `--alts 20,25,30,20` 逐点；H 高 `--h-height`。
- **停留**：`--delay 2`（秒，支持小数如 `0.5`/`2.5` 与大值如 `10`）。
- **转弯**：`--turn 停止转弯` / `协调转弯` / `定点转弯` / `自适应协调转弯` / `不转弯`（全部 5 种已实证）。
- **爬升方式**：`--climb 协调爬升|定点爬升`（`edit` 用 `--climb-all`）。
- **朝向**：`--flight-yaw 90`（航线朝向）、`--stop-yaw 65`（停留朝向）；`edit` 用 `--flight-yaw-all` / `--stop-yaw-all`。
- **循环**：`--loop 2`（全部 2 次）、`--loop 无限`（50 次）、`--loop 3,2,4`（部分循环 2→4 共 3 次）、`--loop 不循环`。
- **起始与结束**：`--over 返航|就地悬停`、`--enter 0..N`、`--end 0..N`。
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

## 可读性与验证
- **全套原生高级设置均已对照 47 份凌动原版样本补齐并经实机回灌验证**：单点按 `3×178(param3=-2.0) + [16零坐标爬升] + [115航线朝向p2=60] + [178转弯] + 16航点 + [115停留朝向p2=65] + [93停留(有停留朝向时+3s)]` 发射；循环在结束点后插 `177 + 16(0,0,0)`；`enter!=1` 在索引 1 插 `177`；`over=loiter` 用 `19(p1=600)`；`end>0` 用 `3×178 + 21 + 112(0.01*end)`。
- `plan` 成功时才发布配套 JSON 和 PNG；已有文件不会被覆盖。重做请换两个新文件名，PNG 名须以 `.png` 结尾。
- CLI 默认的 report 是浅色课堂核对图：H 与航点独立标示、方向和米制比例尺、右侧坐标表、下方题目条件；密集时只省略文字标注，不删绘图点。需要 CJK 字体，可用 LD_PREVIEW_FONT 指定本机字体文件。
- \`verify\` 仅检查本地文件自身的数据结构和坐标，不能替代凌动导入回读或验证题意。

## 格式
`0024` + base64(16B IV) + base64(AES-256-SIC(CTR)/PKCS7(JSON))；明文 JSON 顶层 cTakeOffHeight/missionItems/routeDesign。

License: MIT