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
    """和为兼容旧结构而设的检查入口（现保留作向后兼容）。

    生成器现在会为定点转弯/正数停留在任务序列中写入对应记录：
    - 每次访问：3x DO_CHANGE_SPEED(178) + NAV_WAYPOINT(16) + CONDITION_YAW(115,param1=65) + NAV_DELAY(93,param1=秒)
    - 闭合路线按 route_order 重复访问①并带上同样的停留记录（与原版 26 条样本结构一致）。
    因此定点转弯 + 停留 的闭合路线不再按“降级丢失”拒绝；该函数不再抛错。
    """
    return None
