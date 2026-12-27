"""Shared checks for the GitHub tests."""

from ntk.github.mapping import PUBLIC, Mapped


def readable(mapped: Mapped, login: str, public: bool = True) -> set[str]:
    """The docs `login` may read, resolving groups as the database does (user -> groups ->
    the groups those are members of)."""
    reach = {g.name for g in mapped.groups if login in g.users}
    while True:
        more = {g.name for g in mapped.groups if set(g.groups) & reach} - reach
        if not more:
            break
        reach |= more
    if public:
        reach.add(PUBLIC)
    return {d.slug for d in mapped.docs if login in d.users or set(d.groups) & reach}
