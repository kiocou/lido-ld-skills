"""Normal geometry/sequence reconciliation for known offline classroom routes."""

# Only the inactive repeat setting was observed in the supplied native exports.
NO_REPEAT = (0, 1, 1, "all")


def route_order(point_count, closed, loop):
    """Return the serialized task visit order and geometry-origin row.

    Row 0 remains H and is never a route waypoint. A closed path visits row 1
    again in the task sequence, without adding a new design waypoint.
    Untested repeat configurations are rejected rather than mapped to open
    routes or silently changed to a single lap.
    """
    if not isinstance(closed, bool):
        raise ValueError("闭合状态必须是布尔值，不能代替循环设置")
    if (not isinstance(loop, (list, tuple)) or len(loop) != 4
            or any(type(n) is not int for n in loop[:3]) or tuple(loop) != NO_REPEAT):
        raise ValueError("此循环设置没有已核对的原版样本，不会按不循环导出")
    if point_count < 1:
        raise ValueError("缺少独立的起飞点 H")
    if closed and point_count < 4:
        raise ValueError("当前仅支持至少 3 个普通航点的闭合单圈路线")
    order = tuple(range(1, point_count))
    if closed:
        return order + (1,), 1
    return order, 0


def check_observed_import_loss(closed, waypoints):
    """Refuse only the proven lossy closed-route combination, not all exports.

    No restriction is applied to previews. The sample only proves the
    combination of a closed route, fixed-point turn and a positive hold is
    lossy in this build. This is not a statement about other combinations.
    """
    if closed is not True:
        return
    offending = []
    for number, point in enumerate(waypoints, 1):
        params = point.get("require", point)
        if not isinstance(params, dict):
            continue
        if params.get("turn") in ("loiterCooperation", "定点转弯") and float(params.get("delay", 0)) > 0:
            offending.append(str(number))
    if offending:
        names = "、".join(offending)
        raise ValueError(
            f"未导出 .ld：航点 {names} 的定点转弯和停留时间"
            "在闭合路线降级导入时已证实会丢失。可以继续做预览；已有文件不改。"
        )
