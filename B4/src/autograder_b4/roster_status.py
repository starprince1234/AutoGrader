"""补退选状态（contract 0.46.0）：把本次导入的学生与班级已有名单比对。

放在独立模块里是为了让这几条规则能脱离数据库与重型依赖（解析器、PDF/OCR）单独测试。
``roster.service`` 在确认导入时调用这里的 ``compute_enrollment_statuses``。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

#: 补退选状态，对应 ``EnrollmentPublic.enrollment_status`` 的枚举。
ENROLLMENT_STATUS_NORMAL = "normal"
ENROLLMENT_STATUS_ADDED = "added"
ENROLLMENT_STATUS_DROPPED = "dropped"
ENROLLMENT_STATUSES = (
    ENROLLMENT_STATUS_NORMAL,
    ENROLLMENT_STATUS_ADDED,
    ENROLLMENT_STATUS_DROPPED,
)


def compute_enrollment_statuses(
    existing: Mapping[str, str],
    incoming: Sequence[str],
) -> dict[str, str]:
    """补退选状态：把本次导入的学生与班级已有名单比对。

    ``existing`` 是导入前该班级在册学生 -> 当前状态（含上一轮已被标记 ``dropped`` 的行）；
    ``incoming`` 是本次导入接受的学生学号。规则：

    * 班级此前没有名单（首次导入）→ 所有人 ``normal``（默认正常）；
    * 本次出现、此前不在名单里 → ``added``（补选）；
    * 本次出现、此前状态为 ``dropped``（退选后又回来）→ ``added``（补选）；
    * 本次出现且此前在册为正常/补选 → ``normal``；
    * 此前在册但本次名单里缺失 → ``dropped``（退选；行保留，不删除）。
    """
    ordered = list(dict.fromkeys(incoming))
    existing_numbers = set(existing)
    if not existing_numbers:
        return {number: ENROLLMENT_STATUS_NORMAL for number in ordered}
    result: dict[str, str] = {}
    for number in ordered:
        previous = existing.get(number)
        if previous is None or previous == ENROLLMENT_STATUS_DROPPED:
            result[number] = ENROLLMENT_STATUS_ADDED
        else:
            result[number] = ENROLLMENT_STATUS_NORMAL
    for number in existing:
        if number not in result:
            result[number] = ENROLLMENT_STATUS_DROPPED
    return result
