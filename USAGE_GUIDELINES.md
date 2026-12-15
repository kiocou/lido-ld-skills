
# ld-route-offline 使用规范（模型分级 · 防失效计划 · 使用说明）

> 仓库：https://github.com/kiocou/lido-ld-skills （main 分支）
> 适用软件：凌动地面站（LingDong Ground Station）离线课堂路线
> 文档版本：v2.2.0

本文分两部分：**一、适用范围与计划**（小模型 / 低质模型 / 降智模型分别能做什么、必须遵守什么计划来避免导入失败、打开失败或打开卡顿）；**二、使用说明**（这个 skill 干什么、怎么用、怎样用得更好）。

---

## 一、适用范围与计划

### 1.1 模型分级与适用范围

| 级别 | 典型模型/状态 | 可以用什么 | 必须避开 | 交付要求 |
|---|---|---|---|---|
| **S 标准** | 上下文长、工具调用稳定、能自行计算几何/阅读源码的强模型 | 全部 CLI：plan / make / verify / edit / fixed-stop / decode / encode；templates；spec JSON 逐点参数；循环/爬升/航线与停留朝向/起始结束全套高级参数 | 点间距 <1 m 的密集图形；一次导入超大文件；超范围循环参数（次数不在 1–99 或结束点≤起始点） | 预览 + 核对单 + 用户确认 + verify + 导入结果由用户确认 |
| **A 小模型** | 7B–32B 量级；上下文 8k–32k；工具调用偶发失败；几何/角度计算容易错 | 只用 plan 的命令行参数（不手写 spec JSON）；内置模板 heart/circle/square/triangle/star/line/pent5；全局统一高度/速度；turn = 协调转弯/停止转弯/定点转弯；delay = 0 或 1–5 的整数；点数 ≤32 | 逐点高度/逐点速度；逐点不同停留；loop 圈数；自定义 ENU 模板；超过 32 点的密集图形；批量连续生成 | 必须先出预览图 + 核对单；用户确认后才 make；同一步失败 2 次立即停下转交强模型 |
| **B 低质/降智模型** | 跳步、幻觉坐标、算术/角度常错、上下文被污染、此前多次失败、被限流抽掉推理的模型 | 只用最简模板 square / triangle / circle / line；全局一个高度、一个水平速度、一个垂直速度；turn = 协调转弯 或 停止转弯；delay = 0；closed 按题面；点数 ≤16 | 定点/停留/循环/逐点参数；自定义形状；批量生成；修改已有 .ld | 先预览 + 核对单；用户确认后只输出「基础版」参数（无附加任务项）；失败 1 次就停 |

**怎么判断模型处于低质/降智状态**
- 同一参数算两遍结果不同；忘记 H 与航点是两个对象；把 115 当拐弯标记；把「本地 verify 通过」说成「已导入凌动」；未确认就 make；反复重试同一个失败文件。
- 处理顺序：换新会话/清上下文 → 重新粘贴本规范与本轮核对单 → 降为 B 级档位执行；不要在原会话里反复「再试一次」。
- 小模型不会算 ENU/方位时：不要让它算。改用内置模板生成；或由 S 级模型算好顶点后写入 spec JSON。

### 1.2 安全参数档位（默认建议）

| 参数 | S 标准 | A 小模型 | B 降智/低质 |
|---|---|---|---|
| 航点数 | 默认保护上限 64；超过自动 RDP 简化（须告知用户） | ≤32 | ≤16 |
| 点间距 | ≥1 m；避免密集（历史事故：190 点、中位间距约 1.38 m，导致打开卡死） | 建议 ≥5 m | 建议 ≥10 m |
| 高度/速度 | 全局或逐点（--alts / spec） | 仅全局 | 仅全局 |
| 转弯模式 | 协调/停止/定点/不转弯/自适应 | 协调/停止/定点 | 协调/停止 |
| 停留秒数 | 0 或正数秒（2.5 秒已由用户实导确认） | 0 或 1–5 整数 | 0 |
| 闭合/循环 | closed 布尔；支持不循环 `[0,1,1,"all"]`、指定次数 `[1..99,起点,终点,"all"\|"partial"]`、无限循环 `[50,...]`（均已实导验证） | closed + 不循环或 `--loop 2` 全部循环 | 仅不循环 `[0,1,1,"all"]` |
| 爬升/朝向/起止 | 支持定点爬升、`flightYaw`/`stopYaw`、`enter`/`end`/`over(rtl\|loiter)` | 建议默认协调爬升、不指定朝向、默认返航 | 全部保持默认 |
| 定点+停留+闭合 | 支持，按 1.4 编码 | 支持，但必须先预览+确认 | 不用；遇到转交 S 级 |

> 说明：定点转弯、停留、循环（全部/部分/无限）、定点爬升、航线朝向、停留朝向、起始点、返航点与就地悬停的编码均已对照 47 份凌动原版样本核实并经实机回灌验证。限制 A/B 级只是为了压低模型自身出错率，不是格式限制。

### 1.3 防导入失败 / 打开失败 / 打开卡顿的固定计划（必须按顺序）

**Step 0 环境自检**
```bash
python scripts/ld_route.py doctor        # Crypto/PIL 缺则 python -m pip install pycryptodome pillow
python -m pytest -q                       # 仓库自带回归（53 项）
```

**Step 1 输入冻结核对单**
从题面抄下并写清：题号/来源/版本；H 的独立坐标（或相对描述 → 换算后的坐标）；航点数量；每条边长/角度/方位；每点或全局高度；水平/垂直速度；转弯模式；停留秒数；闭合与否；循环与否；参考方向（正北/图上方指向）。任何一项缺失就停下询问，不猜。

**Step 2 规模与形状体检**
- 航点数量：默认 ≤64（plan 的 --max-points 默认 64，超过会用 RDP 简化，必须在预览里明确告知用户简化前后点数，用户同意才继续）。
- A 级 ≤32，B 级 ≤16；避免 1–2 m 的密集折点；不要生成 190 点这类超密航线。
- 邻点距离 <0.5 m 时预览会跳过文字标签，且 App 更易卡顿；请拉大边长或简化。

**Step 3 只用 CLI 生成，不手拼密文**
- .ld = 「0024」+ base64(IV) + base64(AES-256-CTR 密文)，明文为 {cTakeOffHeight, missionItems, routeDesign}；**任何模型都不手写/手改这段密文**。
- 任务项按 1.4 的编码由 scripts/ld_route.py 的 build/rebuild 生成；不要手工拼 missionItems。
- 唯一例外：用户给的是原版样本且只要用 fixed-stop 改 1–5 秒统一停留时，按原版模板流程走。

**Step 4 先预览，后确认，再出 .ld**
1) plan 出 PNG + spec JSON（两者同名配套、必须新文件名）；
2) 把 PNG 与核对单发给用户；
3) 等用户明确确认可行 / 要求修改；
4) 用户确认后才 make 输出 .ld。

**Step 5 换名与原子输出**
- plan/make 的输出路径若已存在，会直接报错「不会覆盖已有文件，请换名」；重新生成必须换两个新文件名；PNG 必须以 .png 结尾。
- 先用临时文件再原子发布；失败时不留下半套文件；旧文件保持原样。

**Step 6 本地校验 + 原版对照**
- python scripts/ld_route.py verify out.ld            # 只核对本地结构与坐标，不代表凌动能导入
- python scripts/ld_route.py decode out.ld --out out.json
- 需要与原版对照时用 scripts/check_reexport_pair.py；三点闭合、定点、整数 1–5 秒的原版样本可用 scripts/check_fixed_stop_sample.py 审计。
- 输出里的 ground_station_import_tested=false 必须如实呈现；只有用户确认导入正常才能改成「已实导」。

**Step 7 导入前备份与实测**
- 备份 App 自动缓存：%LOCALAPPDATA%\Programs\Lingdong\Ground Station\data\wayPoint（改名或复制成 wayPoint.bak-日期）。
- 不要覆盖用户原版 .ld；测试新文件用新名字；先小文件试导，再导正式文件。
- 导入后核对：是否有「精确设计数据无法恢复」提示；航点卡片上的转弯/停留/高度/速度是否与题面一致。

**Step 8 异常处置**
| 现象 | 原因 | 处置 |
|---|---|---|
| 弹「精确设计数据无法恢复，已按任务航点导入」 | missionItems 编码不被识别（历史上曾把 115/65 当定点转弯） | 不信任该文件的设计参数；按 1.4 重新生成；必要时退出并还原 wayPoint 备份 |
| 打开卡顿 / 无响应 / 启动就卡 | 点数过多、点距过密、或缓存 wayPoint 被坏文件污染 | 结束 LingDongGS 进程；恢复 wayPoint 备份；把点数降到 ≤64（A/B 更少）并重新预览 |
| 提示已存在同名文件 | 输出文件已存在 | 换新文件名重新 plan/make |
| 只有预览、导入失败 | 预览正确但编码/字段不符 | 对照原版样本的 mavCmd 结构逐项核对，或降到「基础版」（turn=coordination、delay=0）先保路线可用 |

### 1.4 任务项编码速查（47 份原版样本 0 差异核实）

| 任务项 | mavCmd | 参数 | 说明 |
|---|---|---|---|
| 航点(导航) | 16 | param1..4=0；x=int(lat*1e7)，y=int(lon*1e7)，z=高度 | H 位于索引 0（`over=loiter` 时与末尾 19 的 z 保持一致） |
| 起始点跳转 | 177 | param1=目标起始航点首条任务索引；param2=1 | 仅 `enter != 1` 时插在索引 `[01]`（`enter=0` 指向航点 1） |
| 速度(每访问 3 条) | 178 | param1=1/2/3；param2=水平(1)或垂直(2,3)；**param3=-2.0（恒定）** | 每次访问都有；不可写成 `-verSpeed` |
| 定点爬升 | 16 | param1..4=0；x=0，y=0，z=目标高度 | `climb="stop"` 时插在航点 16 之前 |
| 航线朝向 | 115 | param1=角度；**param2=60.0**；param3..4=0 | `flightYaw != None` 时插在航点 16 之前 |
| 转弯标记(第4条178) | 178 | param1=0 定点 / 1 不转弯 / 2 自适应协调；param2=-1，param3=-1 | 协调转弯与停止转弯不写这条 |
| 停留朝向 | 115 | param1=角度；**param2=65.0**；param3..4=0 | `stopYaw != None` 时插在航点 16 之后 |
| 停留 | 93 | param1=秒数（可为小数）；**有 `stopYaw` 时自动 `delay + 3.0`** | `delay > 0` 或有 `stopYaw` 时写入 |
| 循环跳转 | 177 + 16 | `177(param1=循环起点首条索引, param2=次数)` + `16(x=0,y=0,z=0)` | 插在循环结束点任务块末尾；无限循环次数=50 |
| 结束：返航(起飞点) | 20 | — | `over="rtl"` 且 `end=0` 时的末尾项 |
| 结束：返航(指定点) | 3×178+21+112 | 3×178(该点速度) + `21(该点降落)` + `112(param1=round(end*0.01,4))` | `over="rtl"` 且 `end > 0` 时替代 20 |
| 结束：就地悬停 | 19 | param1=600；x/y/z=H 坐标与高度 | `over="loiter"` 时替代 20 |

单航点完整顺序：`3×178 速度 → [16零坐标爬升] → [115航线朝向,p2=60] → [178转弯] → 16航点 → [115停留朝向,p2=65] → [93停留]`。
闭合路线：访问序列为 `1..N + 1`（回到①再访问一次，不加设计点），重复访问①也带同样记录。
枚举对照：
- `turn`：协调转弯=`cooperation`；停止转弯=`stop`；定点转弯=`loiterCooperation`；不转弯=`noCooperation`；自适应协调转弯=`adjustCooperation`。
- `climb`：协调爬升=`cooperation`；定点爬升=`stop`。
- `over`：返航=`rtl`；就地悬停=`loiter`。
- `loop`：`[次数, 起点, 终点, "all"|"partial"]`（不循环=`[0,1,1,"all"]`，指定次数 `1..99`，无限循环=`50`，有效循环须满足 `1 <= 起点 < 终点 <= N`）。
**错误示例（禁止）**：把 115 当定点转弯，或把速度 `178` 的 `param3` 写成 `-verSpeed`（非 2.0 时会被 App 判定设计不一致并弹「精确设计数据无法恢复」）。

### 1.5 小模型 / 低质模型执行纪律
- 不做：跳预览、跳确认、覆盖同名文件、手写 missionItems、猜 H 坐标、编造角度/距离、把「verify 通过」说成「已导入凌动」、把 115 当转弯标记。
- 每次交付前必须贴核对单（模板见 references/agent-guidelines.md 第 5 节或按 §2.8）。
- 熔断：A 级同一步失败 2 次 → 停下，改用基础版参数或转交；B 级失败 1 次 → 停下，只给基础版或转交。

---

## 二、使用说明

### 2.1 这个 skill 是干什么的
纯离线的凌动地面站 .ld 航线工具：生成路线预览图、生成/编辑 .ld、解密/加密（查看明文 JSON）、本地校验、以及基于原版样本的受限编辑。不启动地面站、不联网、不连飞机。
- 输入：模板或 spec JSON（起飞点 H、航点经纬度/高度/速度/转弯/停留/闭合/循环）。
- 输出：PNG 预览（report 卡片风格默认）、spec JSON、.ld 文件、明文 JSON。
- 流程：plan → 预览图 → 用户确认 → make → verify →（软件导入由用户确认）。

### 2.2 安装
```bash
git clone https://github.com/kiocou/lido-ld-skills.git
cd lido-ld-skills
python -m pip install -r requirements.txt   # pycryptodome + pillow
python scripts/ld_route.py doctor           # 应输出 OK
python -m pytest -q                         # 应全部通过
```
要求 Python 3.9+（实测 3.12）。把目录放到 agent 的 skills 目录也可（SKILL.md 与 scripts/ 同级）。

### 2.3 基本工作流
1. python scripts/ld_route.py plan ... → 生成预览 PNG + spec JSON（两个都必须新文件名）。
2. 看预览图 + 核对单；请用户确认或修改参数。
3. 用户确认后：python scripts/ld_route.py make spec.json out.ld。
4. python scripts/ld_route.py verify out.ld；需要的话 decode 检查明文。
5. 用户导入凌动，核对转弯/停留/高度/速度/闭合；如有异常按 §1.3 Step 8 处理。

### 2.4 命令速查
| 命令 | 作用 |
|---|---|
| doctor | 检查 Python 与 Crypto/PIL 依赖 |
| templates | 列内置模板 |
| styles | 列预览风格 |
| plan | 用模板/形状与命令行参数生成 spec JSON + 预览 PNG（--spec 与 --preview 必填；不覆盖已有文件） |
| make | 由 spec JSON 生成 .ld（可选 --preview） |
| verify | 本地检查 .ld 结构（不代表凌动导入验证） |
| decode / encode | .ld → JSON / JSON → .ld |
| edit | 修改已有 .ld 的参数（--takeoff / --set-point / --alt-all / --hspeed-all / --vspeed-all / --closed） |
| fixed-stop | 仅对合格原版三点闭合定点样本改统一停留 1–5 秒 |

plan 常用参数：
| 参数 | 说明 |
|---|---|
| --template / --shape | 内置模板名（heart/circle/square/triangle/star/line/pent5）或形状名 |
| --lat --lon | 第①个航点或图形锚点的经纬度（十进制度） |
| --n --size | 点数（或模板默认）与尺寸（米） |
| --alt --hspeed --vspeed | 航点高度/水平/垂直速度（全局） |
| --closed true\|false | 闭合/不闭合 |
| --delay | 停留秒数（可小数，如 0.5 / 2.5 / 10） |
| --turn | 协调转弯/停止转弯/定点转弯/不转弯/自适应协调转弯（英文枚举也可） |
| --climb | 协调爬升/定点爬升（cooperation/stop） |
| --flight-yaw / --stop-yaw | 航线朝向 / 停留朝向（0–360°） |
| --loop | 循环：`不循环` / `2`(全部2次) / `无限`(50次) / `3,2,4`(部分循环2→4共3次) |
| --over / --enter / --end | 结束行为(`返航`/`就地悬停`)、起始点(`0..N`)、返航点(`0..N`) |
| --alts | 逐点高度，如 "20,25,30,20"（按航点顺序） |
| --h-lat --h-lon 或 --h-dms | 独立指定 H 的坐标（--h-dms 支持 DMS，带方向字母不限顺序） |
| --h-below | H 在最低点下方多少米（快捷） |
| --h-rel | H 相对某航点的方位与距离，如 "1,SW,60" |
| --h-height --h-hspeed --h-vspeed --takeoff-height | H 的高度/速度/起飞高度 |
| --heading --heading-edge | 将某条边（默认 1-2）方位对齐到指定角度 |
| --max-points | 点数保护，默认 64（超过会 RDP 简化，须向用户说明） |
| --style --compass --wind --title | 预览风格（默认 report）、指北基准、风向、标题 |
| --spec --preview | 必填；输出文件名必须不存在，否则报错提示换名 |

spec JSON 还支持更多按点字段（via 绕飞段、逐点 turn/delay 等）；S 级模型参照源码与示例使用，A/B 级不要手改。

### 2.5 示例
```bash
# 1) 最简单：心形预览（report 风格）
python scripts/ld_route.py plan --template heart --lat 28.5239 --lon 115.27 \
  --alt 30 --hspeed 4 --vspeed 2 --closed true --style report --title "爱心航线" \
  --spec heart.spec.json --preview heart.png

# 2) 闭合 + 定点转弯 + 停留 2.5 秒
python scripts/ld_route.py plan --template square --lat 31.23 --lon 121.47 \
  --closed true --turn 定点转弯 --delay 2.5 --spec sq.spec.json --preview sq.png
# 用户确认后：
python scripts/ld_route.py make sq.spec.json sq.ld
python scripts/ld_route.py verify sq.ld

# 3) 逐点高度 + 航向对齐
python scripts/ld_route.py plan --template triangle --lat 31.23 --lon 121.47 \
  --alts 20,25,30 --heading 315 --heading-edge 1-2 --spec tri.spec.json --preview tri.png

# 4) 查看/编辑/解码
python scripts/ld_route.py decode sq.ld --out sq.json
python scripts/ld_route.py edit sq.ld sq_v2.ld --alt-all 40 --closed false
```

### 2.6 预览风格
report（默认，卡片式核对图：左侧路线、指北/比例尺/图例、右侧坐标核对表、底部题面条件）、paper、blueprint、neon、sunset、topo、radar、chalk、glass、aero、poster。
- 中文标签需要系统 CJK 字体；可用环境变量 LD_PREVIEW_FONT 指定字体文件。
- 每段标注「长度·方位」；密集路线自动避让/略去文字标注，但不会删绘图点。
- 比例尺显示的米数由图形跨度自动计算；方位角一律真北 0° 顺时针（旋转画面不改变方位角与坐标表）。

### 2.7 常见报错与处理
| 报错/提示 | 处理 |
|---|---|
| 预览输出失败：不会覆盖已有文件，请换名 | 换新 PNG/JSON 文件名重跑，避免覆盖旧交付 |
| 导入弹「精确设计数据无法恢复」 | 按 §1.4 检查任务项编码；禁用旧的自制错编码文件；必要时先出基础版保底 |
| 软件打开卡顿/卡死 | 结束进程，恢复 wayPoint 备份；减少点数/拉大间距（§1.3 Step 2） |
| verify 通过但导入异常 | verify 只查本地结构；按 Step 7–8 核对并回报 |
| Unknown shape / 模板不存在 | 用 templates 命令查看可用模板 |
| 缺 Crypto/PIL | python -m pip install pycryptodome pillow |

### 2.8 怎样用得更好
- 先把题面全部数值写成核对单：H 坐标、航点数、边长/角度/方位、高度、速度、转弯、停留、闭合/循环。缺失项先问，不猜。
- 永远按「预览 → 确认 → 出 .ld → verify → 用户导入确认」的节奏，不做无预览直出。
- 用 report 预览把坐标表/分段核对直接发给用户核对，比文字描述更可靠。
- 文件名带版本与日期，重做换新名；旧交付保留，不覆盖。
- 每次导入高风险参数前备份 wayPoint 缓存。
- 大量/复杂几何（多边、旋转、角度约束）交给 S 级模型或脚本计算，A/B 只用模板。
- 只在用户确认后才把 ground_station_import_tested 当作 true 的依据；否则如实标注未验。
- 参考 references/agent-guidelines.md（输入/交付规范）与 references/compatibility-evidence.md（各能力证据与边界）。