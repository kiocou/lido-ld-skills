---
name: ld-route-offline
description: 纯离线生成、预览、编辑与校验凌动地面站（LingDong Ground Station）.ld 航线文件（仅限民用课堂离线练习）。支持全部 5 种转弯模式、小数停留时长、定点/协调爬升、航线/停留朝向、全部/部分/无限循环、起始点与返航/就地悬停设置，强制遵循“先预览确认再出 .ld”防错流程。当用户需要画航线、生成/修改/解码 .ld 文件、设置起飞点 H 或制作航线预览图时使用。
license: MIT
compatibility: "Python 3.9+；依赖 pycryptodome 与 pillow。纯离线运行。"
metadata:
  version: "3.0.0"
---

# ld-route-offline — 凌动地面站离线 `.ld` 航线技能

> 完整使用准则、模型分级与编码细节见 [USAGE_GUIDELINES.md](USAGE_GUIDELINES.md)；执行细则与核对单见 [references/agent-guidelines.md](references/agent-guidelines.md)；实测能力边界见 [references/compatibility-evidence.md](references/compatibility-evidence.md)。

## 强制防错红线（违反任一条立即停止）

1. **未确认不出 `.ld`**：新建或改参必须先 `plan` 出预览图与 `spec.json` 发给用户；**未获用户明确确认，严禁运行 `make`**。
2. **只走 CLI，绝不手拼密文或 `missionItems`**：必须调用 `scripts/ld_route.py`，严禁手写 `0024` 密文、手改任务项数组或改文件后缀冒充 `.ld`。
3. **缺关键参数就停，一次问全**：缺少起飞点 H、坐标系、高度、速度或边长/角度时，停在 `plan` 之前发一条清单问清，绝不瞎猜或抄演示坐标。
4. **不调用幽灵参数**：严格使用下方真实 CLI 参数（`hexagon`/`pentagon` 是 `--shape` 而非 `--template`；CLI 无 `--via` 选项，`via` 仅限 Python 调用 `make_spec(cfg)`）。
5. **不覆盖已有文件**：`plan` 遇到同名 `.json`/`.png` 会拒绝覆盖，重做必须换新文件名；失败时不交付半套文件。
6. **严禁伪造验收结果**：`verify` 仅校验本地结构（`ground_station_import_tested: false`），绝不能说成“已通过凌动地面站实机导入”。
7. **点数保护与角色隔离**：H 是 `points[0]`（不计入航点数，禁止用 `--set-point 0,...` 改 H）；超过 `--max-points 64` 触发简化时必须明示前后点数并获同意。
8. **异常立即熔断**：同一步连续报错 2 次（弱模型/降智态 1 次）立刻停止重试，汇报报错并给出“退回基础版路线”选项。

## 标准四步工作流（必须按序执行）

```bash
# Step 0: 环境自检（首次执行；缺包时提示安装 requirements.txt）
python scripts/ld_route.py doctor

# Step 1: 冻结参数并生成预览 PNG + spec.json（必须新文件名）
python scripts/ld_route.py plan --template square --lat 31.2304 --lon 121.4737 \
  --size 60 --alt 30 --hspeed 4 --vspeed 2 --closed true \
  --turn 定点转弯 --delay 2.5 --climb 定点爬升 --flight-yaw 90 --stop-yaw 65 \
  --loop 2 --over 返航 --style report --title "示例航线" \
  --spec route_v1.spec.json --preview route_v1.png

# Step 2: 把预览 PNG + 核对单发给用户，明确询问“继续生成 .ld 还是修改参数？”
#         （未得到用户明确确认前，停止在此步！）

# Step 3: 用户确认后，使用同一份 spec.json 生成 .ld 并做本地校验
python scripts/ld_route.py make route_v1.spec.json route_v1.ld
python scripts/ld_route.py verify route_v1.ld
```

## 真实 CLI 参数速查

### 1) `plan` 常用参数
- **模板与形状**：`--template`（`circle | heart | line | pent5 | square | star | triangle`）；`--shape`（另支持 `hexagon | pentagon`）；`--lat --lon --size --n --max-points 64`
- **独立起飞点 H**（三选一）：`--h-lat --h-lon` / `--h-dms "115°16'02\"E,28°31'32\"N"` / `--h-rel "1,SW,60"`；默认 `--h-below 60`；可选 `--h-height --h-hspeed --h-vspeed --takeoff-height`
- **几何与飞行**：`--heading 145 --heading-edge 1-2`；`--alt 30` 或 `--alts 20,25,30,20`；`--hspeed 4 --vspeed 2`
- **转弯 / 停留 / 爬升 / 朝向**：
  - `--turn`：`协调转弯 | 停止转弯 | 定点转弯 | 自适应协调转弯 | 不转弯`
  - `--delay`：秒数（支持小数如 `0.5` / `2.5` 及大值如 `10`）
  - `--climb`：`协调爬升 | 定点爬升`
  - `--flight-yaw` / `--stop-yaw`：0–360° 航线朝向 / 停留朝向
- **闭合 / 循环 / 起止**：
  - `--closed true|false`
  - `--loop`：`不循环` / `2`（全部 2 次）/ `无限`（50 次）/ `3,2,4`（部分循环 2→4 共 3 次）
  - `--over 返航|就地悬停`、`--enter 0..N`、`--end 0..N`
- **预览输出（必填）**：`--spec <新.json> --preview <新.png>`；可选 `--style`（默认 `report`，共 11 种：`report paper blueprint neon sunset topo radar chalk glass aero poster`）、`--compass N|SWE|225`、`--wind 270`、`--title "..."`

### 2) 修改 / 解码 / 校验 / 受限模板命令
```bash
# 修改已有 .ld 到新文件（航点编号 i 从 1 开始，不含 H）
python scripts/ld_route.py edit in.ld out.ld \
  --takeoff 31.229,121.473,50,5,2 --set-point "1,31.230,121.474,35,5,3" \
  --alt-all 30 --hspeed-all 4 --vspeed-all 2 --turn-all 定点转弯 --delay-all 2.5 \
  --climb-all 定点爬升 --flight-yaw-all 90 --stop-yaw-all 65 \
  --closed true --loop "3,2,4" --over 就地悬停 --enter 2 --end 0

# 解码 / 编码 / 校验 / 列出模板与风格
python scripts/ld_route.py decode in.ld --out out.json
python scripts/ld_route.py encode in.json out.ld
python scripts/ld_route.py verify out.ld
python scripts/ld_route.py templates
python scripts/ld_route.py styles

# 原版三点闭合定点模板仅改 1–5s 停留（不改几何与模式）
python scripts/ld_route.py fixed-stop orig.ld out.ld --seconds 3
```

## 任务分流提示
- **同图同设置无损重导**：见 [references/compatibility-evidence.md](references/compatibility-evidence.md)，改完后用 `scripts/check_reexport_pair.py` 做逐项对照。
- **小模型 / 弱模型执行**：严格按 [USAGE_GUIDELINES.md](USAGE_GUIDELINES.md) 第二节的 A/B 级安全档位限制点数与高级参数。
- **交付前必做**：复制 [references/agent-guidelines.md](references/agent-guidelines.md) 第 4 节核对单，如实区分本地 `verify` 与凌动实导状态。
