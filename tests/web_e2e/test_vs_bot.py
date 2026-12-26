"""One player against a bot in the browser (Task 19): to the summary, and again with a reload mid-game.

The player answers every decision with its first option through the page's own controls. The reload run
reloads the page once round 2 has begun: the browser's stored seat takes the player back to the same game,
which goes on to its summary. A third run brings a Clone Wars fleet with a flotilla and a salvo ship.
"""

from __future__ import annotations

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect

from armada.data.cards import load_ship_card
from armada.web.config import load_web_config
from tests.web_e2e import flows

pytestmark = pytest.mark.e2e

NAME = "Carter"
BOT = "habit"
RELOAD_ROUND = 2
# The Clone Wars side with both a flotilla and ships with the salvo token (the Republic has no flotilla).
CLONE_WARS_SIDE = "Separatist Alliance"
CLONE_WARS_FLEET = ("munificent-class-star-frigate", "gozanti-class-cruisers-separatist")


@pytest.mark.parametrize("reload", [False, True], ids=["straight", "reload_mid_game"])
def test_vs_bot_to_summary(site, new_seat, reload):
    cfg = load_web_config()
    me = new_seat()
    flows.create_game(me, site, cfg, NAME)
    flows.add_bot(me, cfg, BOT)
    flows.build_fleet(me, 0)
    expect(flows.deploy_heading(me)).to_be_visible(timeout=flows.STEP_MS)
    flows.place_rest_automatically(me)
    flows.wait_for_table(me)
    humans = {me.me: me}

    if reload:
        flows.play(me, humans, lambda: me.over() or me.view["scene"]["round"] >= RELOAD_ROUND)
        assert not me.over(), "the game ended before the reload"
        before = me.view
        me.view = None
        me.page.reload()
        flows.wait_for_table(me)
        assert me.view["you"] == before["you"]
        assert me.view["answered"] >= before["answered"]
        assert me.view["scene"]["round"] >= RELOAD_ROUND

    flows.play(me, humans, lambda: me.summary is not None)
    expect(flows.summary_heading(me)).to_be_visible(timeout=flows.STEP_MS)
    final = me.summary
    assert final["finished"]
    assert final["scores"] == [p["score"] for p in me.view["scene"]["players"]]
    scores = me.page.get_by_label("Final score")
    expect(scores).to_contain_text(NAME, timeout=flows.STEP_MS)
    for score in final["scores"]:
        expect(scores).to_contain_text(str(score), timeout=flows.STEP_MS)
    assert not me.leaks, me.leaks


def test_flotilla_and_salvo_fleet_vs_bot(site, new_seat):
    cards = [load_ship_card(i) for i in CLONE_WARS_FLEET]
    assert any(c.flotilla for c in cards) and any("salvo" in c.defense_tokens for c in cards)
    cfg = load_web_config()
    me = new_seat()
    flows.create_game(me, site, cfg, NAME)
    flows.add_bot(me, cfg, BOT)
    flows.build_named_fleet(me, CLONE_WARS_SIDE, [c.name for c in cards])
    expect(flows.deploy_heading(me)).to_be_visible(timeout=flows.STEP_MS)
    flows.place_rest_automatically(me)
    flows.wait_for_table(me)
    mine = sorted(s["card_id"] for s in me.view["scene"]["ships"] if s["owner"] == me.me)
    assert mine == sorted(CLONE_WARS_FLEET)
    flows.play(me, {me.me: me}, lambda: me.summary is not None)
    expect(flows.summary_heading(me)).to_be_visible(timeout=flows.STEP_MS)
    assert me.summary["finished"]
    assert not me.leaks, me.leaks
