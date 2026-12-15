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
    """闭合+定点转弯+停留 的导出检查（基于原版样本编码，现允许生成）。

    原版 1S..5S / 转弯模式 样本证实：
    - 停留：mavCmd 93，param1=秒；
    - 定点转弯：第 4 条 178，param1=0.0（不转弯=1.0，自适应协调=2.0），param2=param3=-1；
    - 闭合路线按 route_order 重复访问①并带同样的转弯/停留记录。
    因而不再按“降级丢失”拒绝；本函数保留为兼容入口，直接返回 None。
    """
    return None
