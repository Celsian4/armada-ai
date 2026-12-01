from armada.data.cards import load_ship_card


def test_speed_chart_conversion():
    vsd = load_ship_card("victory-ii-class-star-destroyer")
    assert max(vsd.speed_chart) == 2
    assert vsd.size == "medium"
    cr90 = load_ship_card("cr90-corvette-a")
    assert sorted(cr90.speed_chart) == [1, 2, 3, 4]
    for card in (vsd, cr90):
        for speed, joints in card.speed_chart.items():
            assert len(joints) == speed
            assert all(v in (0, 1, 2) for v in joints)


def test_card_fields():
    neb = load_ship_card("nebulon-b-escort-frigate")
    assert neb.hull > 0
    assert set(neb.shields) == {"front", "left", "right", "rear"}
    assert set(neb.battery) == {"front", "left", "right", "rear"}
    assert len(neb.anti_squadron) == 3
    assert neb.points > 0
