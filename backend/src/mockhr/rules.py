"""Who may see whose pay. HR's own rules, applied to every request."""

from mockhr.directory import Employee

HR_GROUP = "people-ops"


def may_see_pay(viewer: Employee, subject: Employee) -> bool:
    """You see your own pay; People ops sees everyone's; managers see their direct reports'.

    Nothing else: not your manager's, not a peer's, not skip-level reports'. Someone who has
    left sees nothing, even if a stale token still names them.
    """
    if not viewer.active:
        return False
    return (
        viewer.name == subject.name
        or HR_GROUP in viewer.groups
        or (subject.manager == viewer.name and subject.active)
    )
