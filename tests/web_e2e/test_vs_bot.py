"""One player against a bot in the browser (Task 19): to the summary, and again with a reload mid-game.

The player answers every decision with its first option through the page's own controls. The reload run
reloads the page once round 2 has begun: the browser's stored seat takes the player back to the same game,
which goes on to its summary.
"""

from __future__ import annotations

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect

from armada.web.config import load_web_config
from tests.web_e2e import flows

pytestmark = pytest.mark.e2e

NAME = "Carter"
BOT = "habit"
RELOAD_ROUND = 2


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
