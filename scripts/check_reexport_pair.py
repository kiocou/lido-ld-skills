"""Compare two local classroom route JSON snapshots without changing them."""

import argparse
import json
import sys
from pathlib import Path


def _unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("JSON 含重复字段")
        out[key] = value
    return out


def _invalid_constant(_value):
    raise ValueError("JSON 不能含非有限数字")


def _read(path):
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)


def _canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False)


def _validate(snapshot):
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("routeDesign"), dict):
        raise ValueError("没有可核对的精确设计")
    design = snapshot["routeDesign"]
    points, tasks = design.get("points"), snapshot.get("missionItems")
    if not isinstance(points, list) or len(points) < 2 or any(not isinstance(p, dict) for p in points):
        raise ValueError("缺少独立 H 或普通航点")
    ids = [point.get("id") for point in points]
    if any(type(value) is not int for value in ids) or len(set(ids)) != len(ids):
        raise ValueError("起飞点与航点的记录标识缺失或重复")
    if type(design.get("closed")) is not bool or not isinstance(design.get("loop"), list):
        raise ValueError("闭合或循环设置缺失")
    if not isinstance(tasks, list) or not tasks or _canonical(tasks) != _canonical(design.get("missionSequence")):
        raise ValueError("任务记录缺失或设计与任务记录不一致")
    return len(points) - 1, len(tasks)


def compare(original, candidate):
    count, records = _validate(original)
    _validate(candidate)
    if _canonical(original) != _canonical(candidate):
        raise ValueError("原件与重导件的完整数据或字段类型不一致")
    return {"exact_payload_match": True, "waypoints": count, "mission_items": records,
            "ground_station_import_tested": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description="只对照两个已有 JSON 快照，不生成 LD，不验凌动导入。")
    parser.add_argument("original")
    parser.add_argument("candidate")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(compare(_read(args.original), _read(args.candidate)), ensure_ascii=False))
    except (OSError, json.JSONDecodeError, RecursionError):
        print("重导核对未通过：无法读取有效的 JSON 快照", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"重导核对未通过：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
