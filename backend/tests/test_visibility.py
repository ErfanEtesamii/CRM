"""SPEC 1.5: each visibility level returns exactly the expected rows for owner, group mate,
team mate, manager, outsider."""
import pytest
from sqlalchemy import select

from app.core.visibility import visible, with_visibility_flag
from app.modules.identity.models import Team, TeamMember, VisibilityGroup
from tests.conftest import load_user
from tests.demo_models import DemoItem


async def _world(sm, make_user, level):
    async with sm() as s:
        g = VisibilityGroup(name="g", rules={"deal": level, "case": level, "person": level, "company": level})
        other = VisibilityGroup(name="other", rules={"deal": level, "case": level, "person": level, "company": level})
        s.add_all([g, other])
        await s.commit()
    me = await make_user("me@x.com", group=g)
    group_mate = await make_user("gm@x.com", group=g)
    team_mate = await make_user("tm@x.com", group=other)
    manager = await make_user("mgr@x.com", group=other)
    managed = await make_user("managed@x.com", group=other)
    outsider = await make_user("out@x.com", group=other)
    owner = await make_user("owner@x.com", role="owner")
    async with sm() as s:
        t1 = Team(name="t1")
        t2 = Team(name="t2", manager_user_id=manager.id)
        s.add_all([t1, t2])
        await s.flush()
        s.add_all([TeamMember(team_id=t1.id, user_id=me.id), TeamMember(team_id=t1.id, user_id=team_mate.id),
                   TeamMember(team_id=t2.id, user_id=managed.id)])
        items = {}
        for name, u in [("mine", me), ("gm", group_mate), ("tm", team_mate), ("mgr", manager),
                        ("managed", managed), ("out", outsider)]:
            it = DemoItem(title=name, owner_id=u.id)
            s.add(it)
            items[name] = it
        shared = DemoItem(title="related", owner_id=outsider.id, related_user_ids=[me.id])
        s.add(shared)
        await s.commit()
    return dict(me=me, gm=group_mate, tm=team_mate, mgr=manager, managed=managed, out=outsider, owner=owner)


async def _titles(sm, user):
    async with sm() as s:
        user = await load_user(s, user.id)
        rows = (await s.execute(visible(select(DemoItem.title), user, "deal", DemoItem))).scalars().all()
    return set(rows)


ALL = {"mine", "gm", "tm", "mgr", "managed", "out", "related"}


@pytest.mark.parametrize("level,expected_me", [
    ("owner_only", {"mine", "related"}),
    ("owner_and_group", {"mine", "gm", "related"}),
    ("owner_and_team", {"mine", "tm", "related"}),
    ("everyone", ALL),
])
async def test_levels_for_me(sm, make_user, level, expected_me):
    w = await _world(sm, make_user, level)
    assert await _titles(sm, w["me"]) == expected_me
    # owner always sees everything
    assert await _titles(sm, w["owner"]) == ALL


async def test_outsider_sees_only_own(sm, make_user):
    w = await _world(sm, make_user, "owner_and_group")
    # outsider is in group "other" with tm, mgr, managed
    assert await _titles(sm, w["out"]) == {"out", "related", "tm", "mgr", "managed"}
    w2_out = await _titles(sm, w["gm"])
    assert w2_out == {"gm", "mine"}


async def test_manager_sees_team(sm, make_user):
    w = await _world(sm, make_user, "owner_and_team")
    assert await _titles(sm, w["mgr"]) == {"mgr", "managed"}
    # team mate sees me (same team t1) but not managed team
    assert await _titles(sm, w["tm"]) == {"tm", "mine"}
    assert await _titles(sm, w["out"]) == {"out", "related"}


async def test_see_all_permission(sm, make_user):
    await _world(sm, make_user, "owner_only")
    boss = await make_user("seeall@x.com", perms=["visibility.see_all"])
    assert await _titles(sm, boss) == ALL


async def test_hidden_titles_are_masked(sm, make_user):
    w = await _world(sm, make_user, "owner_only")
    peeker = await make_user("peek@x.com", perms=["hidden.see_titles"])
    async with sm() as s:
        u = await load_user(s, peeker.id)
        rows = (await s.execute(with_visibility_flag(select(DemoItem.title), u, "deal", DemoItem))).all()
    assert len(rows) == 7
    assert sum(1 for r in rows if r.is_visible) == 0
    # without the permission: no hidden rows at all
    async with sm() as s:
        me = await load_user(s, w["me"].id)
        rows = (await s.execute(with_visibility_flag(select(DemoItem.title), me, "deal", DemoItem))).all()
    assert {r.title for r in rows} == {"mine", "related"} and all(r.is_visible for r in rows)


async def test_group_change_takes_effect_immediately(sm, make_user):
    w = await _world(sm, make_user, "owner_only")
    async with sm() as s:
        g = VisibilityGroup(name="open", rules={"deal": "everyone"})
        s.add(g)
        await s.flush()
        u = await load_user(s, w["me"].id)
        u.visibility_group_id = g.id
        await s.commit()
    assert await _titles(sm, w["me"]) == ALL
