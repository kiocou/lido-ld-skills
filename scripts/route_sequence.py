"""Normal geometry/sequence reconciliation for known offline classroom routes."""

NO_REPEAT = (0, 1, 1, "all")
LOOP_INFINITE = 50
VALID_LOOP_MODES = ("all", "partial")
VALID_OVER_MODES = ("rtl", "loiter")


def validate_loop(loop, waypoint_count):
    """Validate native routeDesign.loop = [count, start, end, mode].

    Verified against native LingDongGS exports:
    - count == 0: no repeat (no 177 jump emitted).
    - 1 <= count <= 99: repeat count (infinite loop UI exports count == 50).
    - mode: "all" (full route 1..N) or "partial" (subset start..end).
    - Active repeat requires 1 <= start < end <= waypoint_count.
    """
    if (not isinstance(loop, (list, tuple)) or len(loop) != 4
            or any(type(n) is not int for n in loop[:3])
            or loop[3] not in VALID_LOOP_MODES):
        raise ValueError("循环参数格式无效，应为 [次数, 起始点, 结束点, 'all'|'partial']")
    count, start, end, mode = loop
    if count == 0:
        if tuple(loop) == NO_REPEAT:
            return NO_REPEAT
        if waypoint_count >= 1 and 1 <= start <= end <= waypoint_count:
            return (0, start, end, mode)
        raise ValueError("循环起止点无效，不循环时应为 [0, 1, 1, 'all'] 或有效航点区间")
    if not (1 <= count <= 99):
        raise ValueError("循环次数须为 1–99 的正整数（无限循环为 50）")
    if waypoint_count < 2 or not (1 <= start < end <= waypoint_count):
        raise ValueError("循环范围无效：循环结束点必须大于起始点且在 1..航点数 范围内")
    return (count, start, end, mode)


def validate_enter_end_over(enter, end, over, waypoint_count):
    """Validate routeDesign.enter / end / over against verified native encodings."""
    if type(enter) is not int or not (0 <= enter <= waypoint_count):
        raise ValueError(f"起始点 enter 须为 0..{waypoint_count} 的整数")
    if type(end) is not int or not (0 <= end <= waypoint_count):
        raise ValueError(f"返航点 end 须为 0..{waypoint_count} 的整数")
    if over not in VALID_OVER_MODES:
        raise ValueError("结束行为 over 须为 'rtl'（返航）或 'loiter'（就地悬停）")
    return enter, end, over


def route_order(point_count, closed, loop):
    """Return the serialized task visit order and geometry-origin row.

    Row 0 remains H and is never a route waypoint. A closed path visits row 1
    again in the task sequence, without adding a new design waypoint.
    """
    if not isinstance(closed, bool):
        raise ValueError("闭合状态必须是布尔值，不能代替循环设置")
    if point_count < 1:
        raise ValueError("缺少独立的起飞点 H")
    validate_loop(loop, point_count - 1)
    if closed and point_count < 4:
        raise ValueError("当前仅支持至少 3 个普通航点的闭合路线")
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
