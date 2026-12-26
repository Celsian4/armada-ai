# More ships (batch 1): rulings

What was decided while building the 57 new ship cards, the contain, salvo and scatter tokens and the flotilla rules,
where the rules or the design left it open. Design: `docs/superpowers/specs/2026-12-25-more-ships-design.md`.

## Defense tokens

- **Scatter** cancels all attack dice, those locked by or spent on accuracy included. With no die left, a later die
  effect (evade) is skipped, the damage is 0 and no critical effect is offered.
- **Contain** stops the standard critical effect only.
- **Salvo** is a second attack of its own kind (`salvo`), made after the attack it answers, with the printed rear
  battery, at the attacking hull zone. No dice can be added to it, and no salvo answers a salvo.
  - It is not offered when the attack is obstructed and only one rear die reaches the range (that die would be removed).
  - The salvo ship's standing rules are checked again when the salvo starts: a face-up card dealt by the first attack
    (Depowered Armament at long range, Disengaged Fire Control when obstructed) stops it, and the token stays spent.
    Damaged Munitions is not looked at when the token is offered, so it can still take a salvo's only die.
  - A ship destroyed by the attack it answers still fires. While a destruction is held no fleet is checked, so when
    both sides' last ships go, both are scored.

## Flotillas

- Which ship is "the closest" in an overlap is decided as before; only who is dealt damage changes. The owner is still
  asked on a tie even when the answer no longer changes who is dealt a card.
- Under `tournament-2025` a player whose ships are all flotillas has lost, and the website refuses such a fleet. There
  is no commander yet, so this is the only thing that stops it. A fleet holds at most two flotillas there.

## Cards

- Points are the official card values. Some pictures in the Vassal module show Community Edition points
  (six cards: `docs/reference/ship-card-check.md`).
- The Victory I (Republic) has 73 points, after the armada.wiki changelog; Flagship says 75.
- The Gozanti's hull is 3 on all three cards.
- The Rebel Providence Carrier and the Imperial Venator II are unique, but the card format has no field for that, so a
  fleet may hold two. Clone Wars traits are not recorded either. Upgrade slots are recorded and not used.

## Geometry

- Arcs and targeting points are measured from the images of the Vassal module (`tools/README.md`), at 2.37 px per mm,
  and written as measured, not made symmetrical. They are marked unconfirmed: fan-made images, not the real tokens.
- On the MC75, the Starhawk and the Munificent the front and rear arc lines of one side meet off the centre line, and a
  line across the ship joins the two points (`inner_points` `left` and `right`).

## Records

- A record keeps a hash of the cards, hulls and measurements of its game. A record without it, or with another, is
  refused. What only the display reads is left out of the hash: a card's name and upgrade slots, a hull's name and
  drawing.
- The attack's log line names its kind `attack_kind`; the attack sent to the browser calls it `kind`.

## Bots

- The habit bot spends contain on any hit that shows a critical icon the attacker could resolve, salvo whenever it is
  offered, and scatter as it does brace. It spends no token on a hit of no damage.
- These habits are first guesses: they have not been tuned or measured token by token.
