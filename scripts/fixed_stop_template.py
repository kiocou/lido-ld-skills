"""Edit the uniform hold in an eligible original offline classroom template."""

import copy

from check_fixed_stop_sample import _HOLD_RECORD, audit
from check_reexport_pair import _canonical
from preview_outputs import _claimed_path, _flush, _publish_new, _stage_for, _target


def edit_uniform_hold(original, seconds):
    if type(seconds) is not int or seconds not in (1, 2, 3, 4, 5):
        raise ValueError("只支持本样本验过的整数 1–5 秒")
    audit(original)
    candidate = copy.deepcopy(original)
    design = candidate["routeDesign"]
    for point in design["points"][1:]:
        point["require"]["delay"] = float(seconds)
    for sequence in (candidate["missionItems"], design["missionSequence"]):
        for record in sequence:
            if record.get("mavCmd") == _HOLD_RECORD:
                record["param1"] = float(seconds)
    audit(candidate)
    return candidate


def write_fixed_stop_template(original_path, output_path, seconds, read_file, write_file):
    final = _target(output_path)
    if final.suffix.lower() != ".ld":
        raise ValueError("输出文件名必须以 .ld 结尾")
    _claimed_path(final)
    candidate = edit_uniform_hold(read_file(original_path), seconds)
    with _stage_for(final, ".ld") as staged:
        write_file(candidate, staged)
        readback = read_file(staged)
        report = audit(readback)
        if _canonical(candidate) != _canonical(readback):
            raise ValueError("读回数据不同，未发布 .ld")
        _flush(staged)
        _publish_new(staged, final)
    return report
