"""Audit existing fixed-stop snapshots for the observed offline 3-point sample."""

import argparse
import json
import math
import sys

from check_reexport_pair import _read, _validate

# Record markers observed in the official 1–5 second classroom samples.
_VISIT_RECORD = 16
_HOLD_RECORD = 93


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _observed_seconds(value):
    return _number(value) and value in (1, 2, 3, 4, 5)


def _location(point):
    lat, lon = point.get("lat"), point.get("lon")
    if not _number(lat) or not _number(lon) or abs(lat) > 90 or abs(lon) > 180:
        raise ValueError("无法核对航点坐标")
    return int(lat * 10_000_000), int(lon * 10_000_000)


def audit(snapshot):
    count, records = _validate(snapshot)
    design = snapshot["routeDesign"]
    if count != 3 or design["closed"] is not True or design["loop"] != [0, 1, 1, "all"] or any(
        type(value) is not int for value in design["loop"][:3]
    ):
        raise ValueError("此检查只覆盖已取得原版证据的三点闭合、不循环样本")
    points = design["points"]
    point_numbers = {_location(point): number for number, point in enumerate(points)}
    if len(point_numbers) != len(points):
        raise ValueError("无法区分独立 H 与普通航点")
    geometry = design.get("geometry")
    if not isinstance(geometry, dict) or not isinstance(geometry.get("coordinates"), list) or len(geometry["coordinates"]) != count:
        raise ValueError("缺少原版形状记录，不能确认是同一条路线")
    for row, point in zip(geometry["coordinates"], points[1:]):
        expected_point = {"latitude": point["lat"], "longitude": point["lon"]}
        if not isinstance(row, dict) or row.get("id") != point["id"] or row.get("geographic") != expected_point:
            raise ValueError("形状记录与设计航点不一致")
    requirements = [point.get("require") for point in points]
    if any(not isinstance(r, dict) for r in requirements):
        raise ValueError("无法核对航点的设计设置")
    if not _number(requirements[0].get("delay")) or requirements[0]["delay"] != 0:
        raise ValueError("独立 H 的设置与已核实样本不同")
    seconds = requirements[1].get("delay")
    if not _observed_seconds(seconds) or any(
        r.get("turn") != "loiterCooperation" or not _observed_seconds(r.get("delay"))
        or r["delay"] != seconds for r in requirements[1:]
    ):
        raise ValueError("只验证已采样的定点、逐点同值 1–5 秒；其他模式或秒数未验证")

    visits_and_holds = []
    current = None
    for row in snapshot["missionItems"]:
        if not isinstance(row, dict):
            raise ValueError("任务记录无效")
        marker = row.get("mavCmd")
        if marker == _VISIT_RECORD:
            x, y = row.get("x"), row.get("y")
            if type(x) is not int or type(y) is not int:
                raise ValueError("任务坐标格式与原版样本不同")
            current = point_numbers.get((x, y))
            visits_and_holds.append(("visit", current))
        elif marker == _HOLD_RECORD:
            duration = row.get("param1")
            if not _observed_seconds(duration):
                raise ValueError("任务停留超出已有证据范围")
            visits_and_holds.append(("hold", current, duration))

    expected = [("visit", 0)]
    for number in (1, 2, 3, 1):
        expected.extend([("visit", number), ("hold", number, seconds)])
    if visits_and_holds != expected:
        raise ValueError("设计停留与任务记录不一致；闭合回到①时也须有与设计一致的停留")
    if records != 26:
        raise ValueError("任务记录数量与已验证的原版样本不同")
    return {"static_consistency_ok": True, "waypoints": count, "design_hold_seconds": seconds,
            "verified_hold_visits": 4, "closed_returns_to_first": True,
            "ground_station_import_tested": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description="只检查现有路线 JSON 的定点停留一致性，不写 LD。")
    parser.add_argument("snapshot")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(audit(_read(args.snapshot)), ensure_ascii=False))
    except (OSError, json.JSONDecodeError, RecursionError):
        print("预检未通过：无法读取有效的 JSON 快照", file=sys.stderr)
        return 1
    except (ValueError, OverflowError) as error:
        print(f"预检未通过：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
