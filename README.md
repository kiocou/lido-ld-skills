# lido-ld-skills

> **使用准则与防异常规范（必读）**：[USAGE_GUIDELINES.md](USAGE_GUIDELINES.md) · **智能体入口**：[SKILL.md](SKILL.md) · **能力与实测证据**：[references/compatibility-evidence.md](references/compatibility-evidence.md)

纯离线生成、预览、编辑与校验 **凌动地面站（LingDong Ground Station）`.ld`** 航线文件，仅用于民用课堂离线练习，不启动地面站、不联网、不连接飞控。

## 核心能力（经 47 份原版样本 0 差异对照 + 实机回灌验证）
- **预览先行防错流程**：`plan` 生成带指北针、米制比例尺、分段距离/方位标注与坐标表的 PNG 预览（11 种风格，默认 `report`），用户确认后再由冻结 `spec.json` 执行 `make` 输出 `.ld`。
- **完整原生参数支持**：
  - 独立起飞点 H（十进制度 / DMS / 相对某航点方位距离 / 最低点下方偏移）
  - 5 种转弯模式（协调 / 停止 / 定点 / 自适应协调 / 不转弯）与小数停留时长（如 `0.5s` / `2.5s` / `10s`）
  - 全局或逐点爬升方式（协调爬升 / 定点爬升）、航线朝向（`flightYaw`）与停留朝向（`stopYaw`）
  - 闭合航线、全部循环（1–99 次）、部分循环（`start..end`）、无限循环（50 次）
  - 起始点（`enter`）、结束行为（返航 `rtl` / 就地悬停 `loiter`）与指定返航点（`end`）
- **安全与质量保障**：防同名覆盖、默认 64 点防卡死保护、输入边界校验、`decode/encode/edit/verify` 完整工具链，配套 64 项自动化单元测试。

## 快速开始
```bash
python -m pip install -r requirements.txt
python scripts/ld_route.py doctor
python -m unittest discover -s tests -v
```

## 标准工作流
```bash
# 1) 先生成预览图 + spec.json（默认 report 风格，不覆盖已有文件）
python scripts/ld_route.py plan --template square --lat 31.2304 --lon 121.4737 \
  --size 60 --alt 30 --hspeed 4 --vspeed 2 --closed true \
  --turn 定点转弯 --delay 2.5 --climb 定点爬升 --flight-yaw 90 --stop-yaw 65 \
  --loop 2 --over 返航 --title "示例航线" \
  --spec route_v1.spec.json --preview route_v1.png

# 2) 用户确认预览无误后生成 .ld 并本地校验
python scripts/ld_route.py make route_v1.spec.json route_v1.ld
python scripts/ld_route.py verify route_v1.ld

# 3) 修改已有 .ld 到新文件 / 解码查看明文 JSON
python scripts/ld_route.py edit route_v1.ld route_v2.ld \
  --loop "3,2,4" --over 就地悬停 --enter 2 --climb-all 协调爬升 --flight-yaw-all 不指定
python scripts/ld_route.py decode route_v2.ld --out route_v2.json
```

## 内置模板与预览风格
- **模板**（`--template`，见 `templates/`）：`circle`、`heart`、`line`、`pent5`、`square`、`star`、`triangle`（`--shape` 另支持 `hexagon`、`pentagon`）。
- **预览风格**（`--style`，默认 `report`）：`report`、`paper`、`blueprint`、`neon`、`sunset`、`topo`、`radar`、`chalk`、`glass`、`aero`、`poster`；支持 `--compass`（任意基准朝上）、`--wind`（风向箭头）、`--title`。

## 文档导航
- [USAGE_GUIDELINES.md](USAGE_GUIDELINES.md)：十条硬性使用准则、S/A/B 模型分级与熔断机制、四道门 SOP、全量真实 CLI 参数、原生 `.ld` 编码规范与异常排查。
- [SKILL.md](SKILL.md)：面向 AI 智能体的精简触发与执行契约。
- [references/agent-guidelines.md](references/agent-guidelines.md)：智能体防错执行细则与标准化交付核对单。
- [references/compatibility-evidence.md](references/compatibility-evidence.md)：实证能力矩阵与专项审计工具说明。

License: MIT
