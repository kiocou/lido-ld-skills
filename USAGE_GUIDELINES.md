# lido-ld-skills 使用准则与防异常规范

> 仓库：`https://github.com/kiocou/lido-ld-skills`（`main` 分支）  
> 适用范围：凌动地面站（LingDong Ground Station）**民用课堂离线航线设计与 `.ld` 文件生成**  
> 规范版本：`v3.0.0`（基于 47 份原版样本 0 差异对照 + 7 份实机导入回灌验证）

本规范旨在约束各类 AI 智能体（强模型、小模型、长对话降智模型）安全、准确地调用本技能，杜绝编造坐标、跳过确认、手拼密文、参数幻觉、覆盖旧件和死循环重试等异常行为。

---

## 一、十条硬性使用准则（任何模型不可违背）

1. **仅限离线课堂**：只做几何解算、预览图绘制和离线 `.ld` 生成/编辑；绝不连接实机飞控、不执行联网或绕过软件保护的操作、不把任何本地检查说成“实际飞行验证”。
2. **先预览、后确认、再出 `.ld`**：新建或修改航线必须先用 `plan` 生成预览图与 `spec.json` 发给用户；**未收到用户明确确认，严禁执行 `make`**。
3. **只用脚本，绝不手拼密文或任务项**：所有 `.ld` 必须通过 `scripts/ld_route.py`（`make` / `edit` / `encode` / `fixed-stop`）生成；严禁手工拼接 `0024` 密文、手写 `missionItems` JSON，或把其他格式改后缀冒充 `.ld`。
4. **缺参就停，一次问全，绝不瞎猜**：缺失起飞点 H、坐标系、高度、速度、边长/角度或图文看不清时，必须停在出图之前，用一条消息列出所有待确认项；严禁用演示坐标替代 H，严禁从示意图/照片像素里“量”出经纬度。
5. **严禁调用文档外的幽灵参数**：调用 CLI 前必须以本规范第四节的真实参数为准（例如 `hexagon`/`pentagon` 是 `--shape` 而非 `--template`，CLI 没有 `--via` 选项）。
6. **尊重防覆盖与原子输出**：`plan` 禁止覆盖已有 `.json`/`.png`，重做或修改必须换新文件名；生成失败时保留旧文件，绝不交付半套文件或张冠李戴的旧图配新 `.ld`。
7. **点数与点距安全保护**：`plan` 默认 `--max-points 64`；超过 64 点触发 RDP 简化时必须在预览中明示前后点数并获用户同意，严禁静默删点或生成 >100 点、间距 <1 m 的超密航线（曾引发地面站打开卡死）。
8. **严禁伪造验收层级**：`verify` 只校验本地结构与坐标（输出中明确 `ground_station_import_tested: false`），绝不能把它汇报成“已通过凌动地面站导入验证”；只有用户或虚拟桌面实机导入且无降级弹窗才可标“已实导”。
9. **H 与航点、闭合与循环严格隔离**：H 是 `points[0]`（不计入航点数，编号 0 不可当作航点编辑）；闭合（`closed`）指尾点连回①，不等于回 H，也不等于循环（`loop`）；不得为画闭合线擅自多插一个重复航点。
10. **异常立即熔断，禁止死循环重试**：同一步骤报错不得盲目重复尝试；达到熔断上限立即停止，汇报真实报错与当前进度，必要时提供“基础版路线”退路。

---

## 二、智能体能力分级与熔断机制

不同推理能力的模型必须按档位执行，以防小模型或长对话降智模型把复杂路线写坏：

| 级别 | 典型特征 | 允许范围 | 禁止范围 | 熔断阈值 |
|---|---|---|---|---|
| **S 标准级** | 长上下文、几何/工具调用稳定的强模型 | 全部 CLI（`plan/make/edit/verify/decode/encode/fixed-stop`）、全部 7 模板与 8 形状、`spec.json` 逐点参数、全部高级模式（循环/爬升/航线与停留朝向/起止点） | 跳过预览确认；手拼密文/任务项；超范围循环参数；点距 <1 m 超密图形 | 同一步连续失败 **2 次** → 停止并汇报根因与退路 |
| **A 小模型** | 7B–32B、短上下文、偶发参数遗漏或算术不稳 | 仅用 `plan` CLI 参数（不手改 `spec.json`）；内置模板；全局高度/速度；`turn` 选协调/停止/定点；`delay` 为 `0` 或 `1–5` 整数；`loop` 仅不循环或 `--loop 2` 全部循环；点数 ≤32 | 逐点不同高度/速度/停留；部分循环；`flightYaw`/`stopYaw`/`enter`/`end` 组合；手写 ENU 坐标；批量生成 | 同一步失败 **2 次** → 停下改出基础版或转交 S 级 |
| **B 低质/降智** | 出现下方“异常信号”的模型或被限流会话 | 仅用 `square/triangle/circle/line`；全局单一高度/速度；`turn` 仅协调或停止；`delay=0`；不循环；点数 ≤16 | 一切高级参数（定点停留、循环、爬升、朝向、起止点）；修改已有 `.ld`；复杂几何 | 失败 **1 次** → 立即停下，仅交付基础版路线或提示换新会话 |

### 异常 / 降智自检信号（命中任意一条立即降为 B 级并提醒换新会话）
- 同一道题的边长或方位算两遍结果不一致。
- 混淆起飞点 H 与 1 号航点，或用 `--set-point 0,...` 修改 H。
- 调用不存在的 CLI 参数（如 `--via`、`--template hexagon`）且反复重试同一命令。
- 跳过 `plan` 预览直接 `make`，或把 `verify` 通过说成“凌动可正常导入”。
- 手工修改 `missionItems` JSON（如把 `115` 当转弯标记、把速度 `178` 的 `param3` 写成 `-verSpeed`）。

### 高级参数受阻时的保底退路
当高级组合（循环/朝向/定点爬升等）在某环境或题面下受阻时，**不要反复盲改密文**，主动给用户两条明确路径：
1. **退回基础版**：清除附加高级项（`turn=cooperation`、`delay=0`、`climb=cooperation`、不循环、默认返航），先交付一条几何与起飞点 100% 精确的基础 `.ld` 保底；
2. **定位再重试**：先用 `decode` 导出明文 JSON，对照第五节原生编码表逐项排错后再重新生成。

---

## 三、标准作业流程（四道门 SOP）

### Step 0：环境自检（每会话首次执行）
```bash
python scripts/ld_route.py doctor
```
输出 `OK` 方可继续；缺依赖时提示用户执行 `python -m pip install -r requirements.txt`（`pycryptodome` + `pillow`）。

### Step 1：输入冻结（未齐不进下一步）
从题面或用户指令逐项冻结以下字段，标明出处（原题/附件/推导）与状态（已确认/待确认/不适用）：
- **起飞点 H**：十进制度（无后缀一律「纬度, 经度」）或带 N/S/E/W 的 DMS，或相对某航点的方位+距离；
- **几何形状**：航点数、顶点顺序、边长、夹角、基准边方位角、风向/参考北向；
- **飞行参数**：全局或逐点高度（m）、水平速度（m/s）、垂直速度（m/s）；
- **高级行为**：转弯模式、停留时长（s）、爬升方式、航线朝向、停留朝向、闭合（`true/false`）、循环（不循环/次数/全部或部分）、起始点（`enter`）、结束行为（`over`）与返航点（`end`）。

### Step 2：出预览图并等待唯一确认
```bash
python scripts/ld_route.py plan --template square --lat 31.2304 --lon 121.4737 \
  --size 60 --alt 30 --hspeed 4 --vspeed 2 --closed true \
  --turn 定点转弯 --delay 2.5 --climb 定点爬升 --flight-yaw 90 --stop-yaw 65 \
  --loop 2 --over 返航 --style report --title "示例航线" \
  --spec route_v1.spec.json --preview route_v1.png
```
- 将 `route_v1.png` 与冻结核对单发给用户，明确询问：**“确认按此方案生成 `.ld`，还是需要调整参数？”**
- 若用户要求改参数，必须**换新文件名**重新 `plan` 并再次确认。

### Step 3：用户确认后生成 `.ld`
```bash
python scripts/ld_route.py make route_v1.spec.json route_v1.ld
```
仅对已确认的同一份 `spec.json` 执行 `make`；如需配套图，可附 `--preview route_v1_final.png`。

### Step 4：本地校验与分层交付
```bash
python scripts/ld_route.py verify route_v1.ld
```
按 `references/agent-guidelines.md` 中的**交付核对单**如实汇报：预览文件、本地 `verify` 结果（明确未替代凌动实导）、实际 `.ld` 路径与已知风险。

---

## 四、真实 CLI 命令与参数速查（与 `scripts/ld_route.py` 100% 同步）

### 4.1 子命令总览
| 子命令 | 用途 | 核心用法 |
|---|---|---|
| `doctor` | 检查 Python、Crypto、PIL 依赖 | `python scripts/ld_route.py doctor` |
| `templates` | 列出 `templates/` 下 7 个内置模板 | `python scripts/ld_route.py templates` |
| `styles` | 列出 11 种预览图风格 | `python scripts/ld_route.py styles` |
| `plan` | 生成 `spec.json` + 预览 PNG（不覆盖旧件） | `python scripts/ld_route.py plan ... --spec a.json --preview a.png` |
| `make` | 由冻结 `spec.json` 生成 `.ld` | `python scripts/ld_route.py make a.json out.ld [--preview out.png]` |
| `edit` | 修改已有 `.ld` 并输出到新文件 | `python scripts/ld_route.py edit in.ld out.ld [选项...]` |
| `verify` | 校验 `.ld` 本地结构与坐标 | `python scripts/ld_route.py verify out.ld` |
| `decode` / `encode` | `.ld` 与明文 JSON 互转 | `decode in.ld --out out.json` / `encode in.json out.ld` |
| `fixed-stop` | 仅对原版三点闭合定点样本改 1–5s 停留 | `fixed-stop orig.ld out.ld --seconds 3` |

### 4.2 `plan` 真实参数清单
- **形状与模板**：`--template`（`circle` / `heart` / `line` / `pent5` / `square` / `star` / `triangle`）；`--shape`（上述形状外额外支持 `hexagon` / `pentagon`）；`--lat --lon`（锚点十进制度）；`--size`（米）；`--n`（点数）；`--max-points`（默认 `64`）。
- **起飞点 H（三选一，不可混用）**：`--h-lat --h-lon`；`--h-dms "115°16'02\"E,28°31'32\"N"`；`--h-rel "1,SW,60"`；均未传时默认 `--h-below 60`（图形最低点正南 60 m）。另有 `--h-height`、`--h-hspeed`、`--h-vspeed`、`--takeoff-height`。
- **航向与高度速度**：`--heading` + `--heading-edge`（默认 `1-2`）；`--alt`（全局）或 `--alts "20,25,30,20"`（逐点）；`--hspeed`、`--vspeed`。
- **转弯/停留/爬升/朝向**：`--turn`（`协调转弯`/`停止转弯`/`定点转弯`/`自适应协调转弯`/`不转弯` 或英文枚举）；`--delay`（秒，支持小数如 `0.5`/`2.5`）；`--climb`（`协调爬升`/`定点爬升`）；`--flight-yaw`（0–360°）；`--stop-yaw`（0–360°）。
- **闭合/循环/起止**：`--closed true|false`；`--loop`（`不循环` / `2` 全部2次 / `无限` 50次 / `3,2,4` 部分循环2→4共3次）；`--over`（`返航`/`就地悬停`）；`--enter 0..N`；`--end 0..N`。
- **预览输出（必填）**：`--spec <新路径.json>`、`--preview <新路径.png>`；可选 `--style`（默认 `report`，共 11 种：`report paper blueprint neon sunset topo radar chalk glass aero poster`）、`--compass`（默认 `N`）、`--wind`、`--title`。

> **注意**：多段空域绕飞 `via`（如 `"SW,560;SE,330"`）和自定义点列 `enu` 属于 `make_spec(cfg)` 的 Python/JSON 扩展字段，**不是 `plan` 命令行参数**；S 级模型需使用时应通过脚本调用 `make_spec()` 生成 `spec.json` 再配合预览确认。

### 4.3 `edit` 真实参数清单
`--takeoff "lat,lon[,h,hs,vs]"`、`--set-point "i,lat,lon[,h,hs,vs]"`（`i` 从 1 开始，可重复或分号分隔）、`--alt-all`、`--hspeed-all`、`--vspeed-all`、`--turn-all`、`--delay-all`、`--climb-all`、`--flight-yaw-all`（传 `不指定` 可清除）、`--stop-yaw-all`（传 `不指定` 可清除）、`--closed true|false`、`--loop`、`--over`、`--enter`、`--end`。

---

## 五、原生 `.ld` 编码规范速查（47 份原版样本 0 差异核实）

- **加密容器**：`"0024" + base64(16B IV) + base64(AES-256-CTR/PKCS7(UTF-8 JSON))`。
- **单航点任务项严格顺序**：
  `3×178 速度` → `[16 零坐标 定点爬升]` → `[115 航线朝向]` → `[第4条 178 转弯]` → `16 航点` → `[115 停留朝向]` → `[93 停留]`

| 任务项 | `mavCmd` | 精确参数规则 | 易错避坑点 |
|---|---|---|---|
| 起飞点 H | `16` | 位于索引 `0`；`x=int(lat*1e7), y=int(lon*1e7), z=H.height` | `over="loiter"` 时末尾 `19` 的 `z` 须与索引 `0` 一致 |
| 起始点跳转 | `177` | `param1=目标起始航点首条任务索引, param2=1` | 仅 `enter != 1` 时插在索引 `1`；`enter=0` 指向航点 1 |
| 速度三元组 | `178` | 3 条：`p1=1(水平)/2(垂直)/3(垂直)`；**`param3=-2.0` 恒定** | **严禁写成 `-verSpeed`**（`verSpeed≠2` 会被地面站拒认） |
| 定点爬升 | `16` | `x=0, y=0, z=航点高度` | 仅 `climb="stop"` 时插在航点 `16` 之前 |
| 航线朝向 | `115` | `param1=角度, param2=60.0` | 插在航点 `16` 之前 |
| 转弯标记 | `178` | `param1=0(定点)/1(不转弯)/2(自适应), param2=-1, param3=-1` | `cooperation`/`stop` 不写第 4 条 `178` |
| 停留朝向 | `115` | `param1=角度, param2=65.0` | 插在航点 `16` 之后（与航线朝向靠 `60/65` 区分） |
| 停留时长 | `93` | `param1=delay`（支持小数）；**有 `stopYaw` 时为 `delay + 3.0`** | 未加 `3.0` 缓冲会导致导入降级 |
| 循环跳转 | `177 + 16` | `177(p1=循环起点首条索引, p2=次数)` + `16(0,0,0)` | 插在循环结束点块末尾；`1..99` 次，无限循环=`50`；须 `1 <= start < end <= N` |
| 结束动作 | `20` / `19` / `3×178+21+112` | `rtl` 且 `end=0` 用 `20`；`loiter` 用 `19(p1=600, H坐标与高度)`；`rtl` 且 `end>0` 用 `3×178(该点速度)+21(降落)+112(p1=round(end*0.01,4))` | `end` 索引藏在 `112` 的 `0.01 * end` 中 |

---

## 六、异常排查与缓存恢复

- **导入提示「精确设计数据无法恢复，已按任务航点导入」**：不要信任该文件的设计参数；用 `decode` 核对 `178.param3` 是否为 `-2.0`、`loop` 是否满足 `start < end`、`stopYaw` 的 `93` 是否加了 `3.0`、`loiter` 的 `19.z` 是否等于 `missionItems[0].z`；使用最新版 `ld_route.py` 重新生成。
- **地面站打开卡顿或启动即卡死**：先结束 `LingDongGS` 进程，备份/清理自动缓存 `%LOCALAPPDATA%\Programs\Lingdong\Ground Station\data\wayPoint`；将航点数降至 `≤64`（A/B 级更少）、拉大点距后重出预览。
- **提示「不会覆盖已有文件，请换名」**：正常防覆盖保护生效，更换新的 `--spec` / `--preview` 文件名即可。
- **预览图中文方块/乱码**：系统缺少 CJK 字体，设置环境变量 `LD_PREVIEW_FONT` 指向本机中文字体文件（如 `msyh.ttc` / `simhei.ttf`）。

遵守以上准则，可确保从任意强弱模型到凌动地面站实机导入的全链路稳定可控。
