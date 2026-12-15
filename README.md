# lido-ld-skills

纯离线生成 / 编辑 **凌动地面站 (LingDong Ground Station) `.ld`** 航线文件，不启动地面站、不联网。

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
  --set-point "1,28.5203,115.2688,35,5,3" --alt-all 30 --hspeed-all 4 --vspeed-all 2 --closed true
python scripts/ld_route.py decode in.ld out.json
python scripts/ld_route.py encode in.json out.ld
python scripts/ld_route.py verify out.ld
```

## 格式
`0024` + base64(16B IV) + base64(AES-256-SIC(CTR)/PKCS7(JSON))；明文 JSON 顶层 cTakeOffHeight/missionItems/routeDesign。

License: MIT