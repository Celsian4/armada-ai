"""The lobby: a passcode, game settings, two seats with their secret tokens, fleets, the names players give their
ships, ready flags and the stage.

Pure model, no networking: the hub calls these functions from players' messages and the store saves
``Lobby.to_storage()``. Every refusal is a ``LobbyError`` whose text is a sentence a player can read.
"""

from __future__ import annotations

import functools
import itertools
import math
import random
import secrets
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from armada.data.config import Measurements, PlayArea
from armada.rulesets.loader import BUILTIN_DIR, MANIFEST_NAME, FeatureInfo, RulesetError, list_features
from armada.scenarios.scenario import PLAYERS
from armada.seats.registry import HUMAN, validate_seat_name
from armada.web.config import WebConfig
from armada.web.fleets import CardInfo, SquadronInfo, auto_fleet, auto_squadrons, catalog, check_fleet, fleet_rules

MM_PER_INCH = 25.4  # unit conversion: a custom table's size arrives in inches
SEED_BITS = 64  # size of a game's random seed, as the engine draws its own seeds
HOST_SEAT = 0  # the seat of the player who made the lobby
GUEST_SEAT = 1
SQUADRONS = "squadrons"  # the rules' feature switch without which a fleet holds only ships
SQUADRONS_OFF = "This game is played without squadrons; take the squadrons out of your fleet."
SECONDS_PER_MINUTE = 60  # unit conversion: a move timer's bounds are told in minutes where they are whole ones
CUSTOM_AREA_SIDES = 2  # a custom table is (width, length)
# A character of a ship's name that shows nothing by itself: by its Unicode category (blanks, line ends, control
# characters, zero-width ones), or one of the few letters, symbols and marks that are drawn as nothing.
_UNSEEN_CATEGORIES = frozenset({"Zs", "Zl", "Zp", "Cc", "Cf"})
_UNSEEN_CHARACTERS = (frozenset("\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0")
                      | {chr(c) for c in (*range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0))})
# What sets the direction of the text after it (embeddings, overrides, isolates and their ends): in a ship's name it
# would turn the words around the name on the other player's screen too. ``str.translate`` drops what maps to None.
_DIRECTIONS = dict.fromkeys((*range(0x202A, 0x202F), *range(0x2066, 0x206A)))


class LobbyError(Exception):
    """A request the lobby refuses; the message is shown to the player."""


class Stage(StrEnum):
    LOBBY = "lobby"  # waiting for the second seat to be filled
    FLEETS = "fleets"  # building fleets, until both are legal and ready
    SETUP = "setup"
    PLAYING = "playing"
    FINISHED = "finished"
    ENDED_BY_UPDATE = "ended_by_update"


_OPEN_STAGES = (Stage.LOBBY, Stage.FLEETS)  # seats, fleets and ready flags can still change


@functools.cache
def _features(ruleset: str) -> tuple[FeatureInfo, ...]:
    """The feature switches a built-in ruleset declares (they do not change while the server runs); none for
    rules that are no longer there."""
    try:
        return list_features(ruleset)
    except (RulesetError, OSError):
        return ()


@dataclass(frozen=True)
class Settings:
    ruleset: str
    points_limit: int
    play_area: str | tuple[float, float]  # a preset's name, or a custom (width_in, length_in)
    # The rules' feature switches by name. None in a lobby saved before switches were settings: the rules'
    # defaults (the store gives a game in play its record's own). As asked for, until ``new_lobby`` checks them.
    features: Mapping[str, bool] | None = field(default=None, hash=False)
    move_seconds: int | None = None  # the move timer: each person's time for a turn; None (or 0, as asked for): off

    @property
    def switches(self) -> dict[str, bool]:
        """Every switch the rules declare, on or off: the chosen ones, the rules' defaults for the rest. A saved
        switch the rules no longer declare is left out."""
        defaults = {f.name: f.default for f in _features(self.ruleset)}
        return defaults | {name: on for name, on in (self.features or {}).items() if name in defaults}

    def to_json(self) -> dict[str, Any]:
        area = self.play_area if isinstance(self.play_area, str) else list(self.play_area)
        return {"ruleset": self.ruleset, "points_limit": self.points_limit, "play_area": area,
                "features": self.switches, "move_seconds": self.move_seconds}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Settings:
        area = data["play_area"]
        features = data.get("features")
        move_seconds = data.get("move_seconds")  # none in a lobby saved before there were move timers
        if not _is_whole_number(move_seconds) or move_seconds <= 0:  # off, or damaged: the game is whole without one
            move_seconds = None
        return cls(data["ruleset"], data["points_limit"], area if isinstance(area, str) else tuple(area),
                   None if features is None else dict(features), move_seconds)


@dataclass
class Seat:
    """One side of the table: empty, a person (``token``) or a bot (``bot``, its name in the seat registry)."""

    name: str = ""
    token: str | None = None  # the person's secret; never sent to anyone else
    bot: str | None = None
    faction: str = ""
    fleet: tuple[str, ...] = ()  # ship card ids
    squadrons: tuple[str, ...] = ()  # squadron card ids (a ship is known by its place in ``fleet``)
    names: tuple[str, ...] = ()  # each ship's name, always as long as ``fleet``; "" for an unnamed ship
    ready: bool = False

    @property
    def taken(self) -> bool:
        return self.token is not None or self.bot is not None

    def to_storage(self) -> dict[str, Any]:
        return {"name": self.name, "token": self.token, "bot": self.bot, "faction": self.faction,
                "fleet": list(self.fleet), "squadrons": list(self.squadrons), "names": list(self.names),
                "ready": self.ready}

    @classmethod
    def from_storage(cls, data: dict[str, Any]) -> Seat:
        fleet = tuple(data["fleet"])
        names = data.get("names")  # none in a lobby saved before ships had names
        return cls(name=data["name"], token=data["token"], bot=data["bot"], faction=data["faction"], fleet=fleet,
                   squadrons=tuple(data.get("squadrons", ())),  # none in a lobby saved before there were squadrons
                   names=tuple(names) if _names_fit(names, fleet) else _unnamed(fleet), ready=data["ready"])


@dataclass
class Lobby:
    passcode: str
    settings: Settings
    seats: list[Seat]  # always one per player; ``seats[HOST_SEAT]`` is the host
    stage: Stage
    host_token: str
    seed: int  # the game's randomness (obstacles, first player, dice) starts here; never sent to a browser

    def to_json(self, viewer_token: str | None) -> dict[str, Any]:
        """The lobby as one viewer may see it: no tokens, and no opponent's fleet, nor its ships' names, while
        fleets are being built.

        A seat's ``host`` says, to every viewer alike, whether it is the seat of the player who made the game;
        ``is_host`` whether the viewer is that player."""
        viewer = _seat_of(self, viewer_token)
        fleets_shown = self.stage not in _OPEN_STAGES
        cards = _cards_by_id()
        seats = []
        for index, seat in enumerate(self.seats):
            # A saved card may be gone since.
            fleet = [cards[card_id] for card_id in (*seat.fleet, *seat.squadrons) if card_id in cards]
            shown = {"taken": seat.taken, "name": seat.name, "is_you": index == viewer, "host": index == HOST_SEAT,
                     "is_bot": seat.bot is not None,
                     "bot": seat.bot, "faction": seat.faction, "ready": seat.ready,
                     "ships": sum(card.kind == "ship" for card in fleet),
                     "squadron_count": sum(card.kind == "squadron" for card in fleet),
                     "points": sum(card.points for card in fleet)}
            if fleets_shown or index == viewer:
                shown["fleet"] = list(seat.fleet)
                shown["squadrons"] = list(seat.squadrons)
                shown["names"] = list(seat.names)
            seats.append(shown)
        return {"passcode": self.passcode, "stage": self.stage.value, "settings": self.settings.to_json(),
                "seats": seats, "is_host": viewer == HOST_SEAT,
                "problems": [] if viewer is None else _fleet_problems(self, self.seats[viewer])}

    def to_storage(self) -> dict[str, Any]:
        """Everything, tokens included, as JSON data for the server's own data dir. Never send this to a browser."""
        return {"passcode": self.passcode, "settings": self.settings.to_json(),
                "seats": [seat.to_storage() for seat in self.seats], "stage": self.stage.value,
                "host_token": self.host_token, "seed": self.seed}

    @classmethod
    def from_storage(cls, data: dict[str, Any]) -> Lobby:
        return cls(passcode=data["passcode"], settings=Settings.from_json(data["settings"]),
                   seats=[Seat.from_storage(seat) for seat in data["seats"]], stage=Stage(data["stage"]),
                   host_token=data["host_token"], seed=data["seed"])


def _cards_by_id() -> dict[str, CardInfo | SquadronInfo]:
    return {card.id: card for card in catalog()}


def _has_squadrons(settings: Settings) -> bool:
    """Whether the game's rules have squadrons, and with the switch on."""
    return settings.switches.get(SQUADRONS, False)


def _fleet_problems(lobby: Lobby, seat: Seat) -> list[str]:
    """What is wrong with a seat's fleet, as sentences. Squadrons in a game without them are one problem, whatever
    they are: the rest is then said of the ships alone."""
    settings = lobby.settings
    flown = _has_squadrons(settings)
    problems = check_fleet(seat.fleet, seat.faction, settings.points_limit, fleet_rules(settings.ruleset),
                           seat.squadrons if flown else ())
    if seat.squadrons and not flown:
        problems.append(SQUADRONS_OFF)
    return problems + _name_problems(seat.names)


def _name_problems(names: Sequence[str]) -> list[str]:
    """A sentence for each name several ships of one fleet share, whatever its capitals."""
    alike: dict[str, list[str]] = {}
    for name in names:
        if name:
            alike.setdefault(name.casefold(), []).append(name)
    return [f'More than one of your ships is called "{same[0]}"; give each a name of its own.'
            for same in alike.values() if len(same) > 1]


def _unnamed(fleet: Sequence[str]) -> tuple[str, ...]:
    """The names of a fleet whose ships have none."""
    return ("",) * len(fleet)


def _names_fit(names: object, fleet: Sequence[str]) -> bool:
    """Whether ``names`` (from a browser or a file: any value at all) is a list with one text for each card."""
    return (isinstance(names, Sequence) and not isinstance(names, str) and len(names) == len(fleet)
            and all(isinstance(name, str) for name in names))


def ship_names(lobby: Lobby) -> dict[int, str]:
    """The named ships of the lobby's game by uid. The game numbers its ships through the first seat's fleet and
    then the second's (``armada.engine.setup.new_game``), each in the order of its cards."""
    names = itertools.chain.from_iterable(seat.names for seat in lobby.seats)
    return {uid: name for uid, name in enumerate(names) if name}


def _seat_of(lobby: Lobby, token: object) -> int | None:
    """The seat ``token`` belongs to. A bot's seat has no token, so nothing matches it."""
    if not isinstance(token, str) or not token:
        return None
    try:
        offered = token.encode()
    except UnicodeEncodeError:  # e.g. a lone surrogate from JSON; no token we issue looks like that
        return None
    for index, seat in enumerate(lobby.seats):
        if seat.token is not None and secrets.compare_digest(seat.token.encode(), offered):
            return index
    return None


def _ruleset_ids() -> list[str]:
    return sorted(p.parent.name for p in BUILTIN_DIR.glob(f"*/{MANIFEST_NAME}"))


def _is_whole_number(value: object) -> bool:
    return type(value) is int  # ``type is``: true/false are not numbers here


def checked_switches(ruleset: str, asked: object, pins: Mapping[str, bool] | None = None) -> dict[str, bool]:
    """Every switch ``ruleset`` declares, on or off: its defaults, then a scenario's ``pins``, then the switches
    ``asked`` for (a browser's: any value at all), as ``armada.rulesets.switches.resolve_switches`` decides them.
    ``LobbyError`` for a name the rules do not declare, a value that is not on or off, a pinned switch asked
    the other way, and a switch that is on while one it needs is off."""
    features = {f.name: f for f in _features(ruleset)}
    asked = {} if asked is None else asked
    pins = pins or {}
    if not isinstance(asked, Mapping):
        raise LobbyError("The rules' switches are given by name, each on or off.")
    for name, value in asked.items():
        if name not in features:
            if not features:
                raise LobbyError(f"These rules have no switches, so {name!r} cannot be set.")
            raise LobbyError(f"These rules have no switch called {name!r}; they have: {', '.join(features)}.")
        if not isinstance(value, bool):
            raise LobbyError(f"{features[name].title} is either on or off.")
        if name in pins and pins[name] != value:
            raise LobbyError(f"{features[name].title} is always {'on' if pins[name] else 'off'} in this scenario.")
    on = {name: f.default for name, f in features.items()} | dict(pins) | dict(asked)
    for name, feature in features.items():
        for need in feature.requires if on[name] else ():
            if need in features and not on[need]:
                raise LobbyError(f"{feature.title} needs {features[need].title}, which is off.")
    return on


def _duration(seconds: int) -> str:
    """A time as a player reads it: in minutes when it is whole ones, else in seconds."""
    whole_minutes = seconds % SECONDS_PER_MINUTE == 0
    count, unit = (seconds // SECONDS_PER_MINUTE, "minute") if whole_minutes else (seconds, "second")
    return f"{count} {unit}{'' if count == 1 else 's'}"


def _checked_move_seconds(seconds: object, cfg: WebConfig) -> int | None:
    """The move timer asked for (a browser's: any value at all), None when it is off; ``LobbyError`` for one that is
    not whole seconds within the config's bounds."""
    if seconds is None or (_is_whole_number(seconds) and seconds == 0):
        return None
    low, high = cfg.move_timer_min_s, cfg.move_timer_max_s
    if not _is_whole_number(seconds) or not low <= seconds <= high:
        raise LobbyError(f"A move timer is off, or from {_duration(low)} to {_duration(high)}.")
    return seconds


def _checked_settings(settings: Settings, cfg: WebConfig) -> Settings:
    """``settings`` if the config and the rules allow them (a custom table as a tuple, every switch named, a move
    timer that is off as None); otherwise ``LobbyError``."""
    if settings.ruleset not in _ruleset_ids():
        raise LobbyError(f"There are no rules called {settings.ruleset!r}; choose one of: {', '.join(_ruleset_ids())}.")
    switches = checked_switches(settings.ruleset, settings.features)
    points = settings.points_limit
    if not _is_whole_number(points) or not cfg.points_min <= points <= cfg.points_max:
        raise LobbyError(f"Fleet points must be a whole number from {cfg.points_min} to {cfg.points_max}.")
    move_seconds = _checked_move_seconds(settings.move_seconds, cfg)
    area = settings.play_area
    if isinstance(area, str):
        if area not in cfg.play_area_presets:
            raise LobbyError(f"There is no table called {area!r}; choose one of: {', '.join(cfg.play_area_presets)}, "
                             "or give a custom size.")
        return Settings(settings.ruleset, points, area, switches, move_seconds)
    low, high = cfg.custom_area_min_in, cfg.custom_area_max_in
    sides = tuple(area) if isinstance(area, Sequence) else ()
    if (len(sides) != CUSTOM_AREA_SIDES
            or not all(type(side) in (int, float) and math.isfinite(side) and low <= side <= high for side in sides)):
        raise LobbyError(f"A custom table's width and length must each be from {low} to {high} inches.")
    return Settings(settings.ruleset, points, sides, switches, move_seconds)


def play_area(settings: Settings, m: Measurements) -> PlayArea:
    """The table of a lobby's settings. A custom table is all setup area, like the smallest preset."""
    if isinstance(settings.play_area, str):
        return PlayArea.from_preset(m, settings.play_area)
    width_in, length_in = settings.play_area
    return PlayArea.custom(width_in * MM_PER_INCH, length_in * MM_PER_INCH)


def _tidied(name: str, max_chars: int) -> str:
    """A typed name with outer blanks dropped, inner blanks single, cut to ``max_chars``; "" if it is only blanks."""
    return " ".join(name.split())[:max_chars].rstrip()


def _clean_name(name: object, cfg: WebConfig) -> str:
    """A player's display name, tidied and cut to the config's length."""
    cleaned = _tidied(name, cfg.name_max_chars) if isinstance(name, str) else ""
    if not cleaned:
        raise LobbyError("Please enter a name.")
    return cleaned


def _ship_name(name: str, cfg: WebConfig) -> str:
    """A ship's name: without marks that set the text's direction, composed (NFC), tidied and cut to the config's
    length; "" (unnamed) with nothing in it to see.

    A name it gives is given back as it is. The page tidies a name the same way before it sends it
    (``tidyShipName`` in web/src/lib/format.ts), since it knows the answer to its message by the names in it."""
    tidied = _tidied(unicodedata.normalize("NFC", name.translate(_DIRECTIONS)), cfg.ship_name_max_chars)
    seen = any(unicodedata.category(c) not in _UNSEEN_CATEGORIES and c not in _UNSEEN_CHARACTERS for c in tidied)
    return tidied if seen else ""


def normalise_passcode(text: str, cfg: WebConfig) -> str:
    """A typed passcode in its stored form: upper case, no blanks or dashes. ``LobbyError`` if it cannot be one."""
    code = "".join(c for c in text.upper() if not c.isspace() and c != "-") if isinstance(text, str) else ""
    if len(code) != cfg.passcode_length or not set(code) <= set(cfg.passcode_alphabet):
        raise LobbyError(f"A passcode is {cfg.passcode_length} characters from {cfg.passcode_alphabet}.")
    return code


def new_lobby(settings: Settings, host_name: str, cfg: WebConfig, rng: random.Random) -> tuple[Lobby, str]:
    """A lobby with the host in the first seat, and the host's token.

    ``rng`` gives the passcode and the game's seed; tokens are secrets and come from the system's own source.
    The caller makes sure no other open lobby has the same passcode.
    """
    settings = _checked_settings(settings, cfg)
    name = _clean_name(host_name, cfg)
    passcode = "".join(rng.choice(cfg.passcode_alphabet) for _ in range(cfg.passcode_length))
    token = secrets.token_urlsafe()
    seats = [Seat() for _ in range(PLAYERS)]
    seats[HOST_SEAT] = Seat(name=name, token=token)
    lobby = Lobby(passcode=passcode, settings=settings, seats=seats, stage=Stage.LOBBY, host_token=token,
                  seed=rng.getrandbits(SEED_BITS))
    return lobby, token


def _advance(lobby: Lobby) -> None:
    """Move to the next stage when this one is done: both seats filled, then both fleets legal and ready."""
    if lobby.stage is Stage.LOBBY and all(seat.taken for seat in lobby.seats):
        lobby.stage = Stage.FLEETS
    if lobby.stage is Stage.FLEETS and all(seat.ready and not _fleet_problems(lobby, seat) for seat in lobby.seats):
        lobby.stage = Stage.SETUP


def _require_open(lobby: Lobby, refusal: str) -> None:
    if lobby.stage not in _OPEN_STAGES:
        raise LobbyError(refusal)


def join(lobby: Lobby, name: str, cfg: WebConfig, rng: random.Random) -> str:
    """Seat a new player in the empty seat and return their token. ``rng`` is unused: tokens are secrets."""
    cleaned = _clean_name(name, cfg)
    empty = next((seat for seat in lobby.seats if not seat.taken), None)
    if empty is None or lobby.stage is not Stage.LOBBY:
        raise LobbyError("This game is full.")
    empty.name, empty.token = cleaned, secrets.token_urlsafe()
    _advance(lobby)
    return empty.token


def rejoin(lobby: Lobby, token: str) -> int:
    """The seat index of the player holding ``token``."""
    seat = _seat_of(lobby, token)
    if seat is None:
        raise LobbyError("You do not have a seat in this game; join it with the passcode.")
    return seat


def _check_cards(card_ids: object, kind: str, not_a_list: str, word: str, most: int) -> None:
    """``LobbyError`` unless ``card_ids`` (a browser's: any value at all) is a list of at most ``most`` cards of
    ``kind``; the refusals say ``not_a_list``, or call one of them a ``word``."""
    if (isinstance(card_ids, str) or not isinstance(card_ids, Sequence)
            or not all(isinstance(card_id, str) for card_id in card_ids)):
        raise LobbyError(not_a_list)
    if len(card_ids) > most:
        raise LobbyError(f"A fleet can have at most {most} {word}s.")
    known = _cards_by_id()
    for card_id in card_ids:
        if card_id not in known or known[card_id].kind != kind:
            raise LobbyError(f"{card_id!r} is not a {word} you can play.")


def set_fleet(lobby: Lobby, token: str, faction: str, card_ids: Sequence[str], cfg: WebConfig,
              names: Sequence[str] | None = None, squadrons: Sequence[str] = ()) -> None:
    """Save a player's side, ships (``card_ids``), the ships' names and squadrons; the seat is no longer ready.

    The fleet may still be illegal (over the points limit, or with squadrons in a game without them), but neither list
    longer than the config's limit for it.
    ``names`` has one name for each ship ("" or nothing to see: unnamed), which is tidied and cut to the config's
    length; None leaves every ship unnamed.
    """
    seat = lobby.seats[rejoin(lobby, token)]
    _require_open(lobby, "Fleets can no longer be changed.")
    factions = fleet_rules(lobby.settings.ruleset).factions
    if faction not in factions:
        raise LobbyError(f"{faction!r} is not a side in this game; choose one of: {', '.join(factions)}.")
    _check_cards(card_ids, "ship", "A fleet is a list of cards.", "card", cfg.fleet_max_cards)
    _check_cards(squadrons, "squadron", "A fleet's squadrons are a list of cards.", "squadron", cfg.fleet_max_squadrons)
    if names is None:
        names = _unnamed(card_ids)
    if not _names_fit(names, card_ids):
        raise LobbyError("A fleet's names are a list with one name for each of its cards.")
    seat.faction, seat.fleet, seat.squadrons, seat.ready = faction, tuple(card_ids), tuple(squadrons), False
    seat.names = tuple(_ship_name(name, cfg) for name in names)


def set_ready(lobby: Lobby, token: str, ready: bool) -> None:
    """Mark a player ready (only with a legal fleet) or not ready; the game moves to setup when both are ready."""
    seat = lobby.seats[rejoin(lobby, token)]
    _require_open(lobby, "The game has already moved on from fleet building.")
    if not isinstance(ready, bool):
        raise LobbyError("Ready is either yes or no.")
    if ready:
        problems = _fleet_problems(lobby, seat) if seat.faction else ["Choose a side and build a fleet first."]
        if problems:
            raise LobbyError("Your fleet is not ready: " + " ".join(problems))
    seat.ready = ready
    _advance(lobby)


def clear_ready(lobby: Lobby) -> None:
    """Nobody has said they are ready: people say so again (as before a rematch); a bot always is."""
    for seat in lobby.seats:
        seat.ready = seat.bot is not None


def _require_host(lobby: Lobby, token: object, refusal: str) -> None:
    if _seat_of(lobby, token) != HOST_SEAT:
        raise LobbyError(refusal)


def _other_seat(lobby: Lobby, seat: object, refusal: str) -> Seat:
    """The seat at index ``seat``, which must not be the host's own."""
    if not _is_whole_number(seat) or not 0 <= seat < len(lobby.seats):
        raise LobbyError("There is no such seat.")
    if seat == HOST_SEAT:
        raise LobbyError(refusal)
    return lobby.seats[seat]


def set_bot(lobby: Lobby, host_token: str, seat: int, bot_name: str, faction: str) -> None:
    """Give an empty seat (or another bot's seat) to a bot, with a fleet of ``faction``, squadrons in it when the game
    has them, ready to play."""
    _require_host(lobby, host_token, "Only the host can add a bot.")
    _require_open(lobby, "Bots can only be added before the game starts.")
    target = _other_seat(lobby, seat, "You cannot give your own seat to a bot.")
    if target.token is not None:
        raise LobbyError(f"{target.name} is in that seat; remove them first.")
    try:
        if not isinstance(bot_name, str) or bot_name == HUMAN:
            raise ValueError
        validate_seat_name(bot_name)
    except ValueError:
        raise LobbyError(f"There is no bot called {bot_name!r}.") from None
    settings = lobby.settings
    rules = fleet_rules(settings.ruleset)
    if faction not in rules.factions:
        raise LobbyError(f"{faction!r} is not a side in this game; choose one of: {', '.join(rules.factions)}.")
    try:
        fleet = auto_fleet(faction, settings.points_limit, rules, squadrons=_has_squadrons(settings))
    except ValueError:
        raise LobbyError(f"No {faction} ship fits within {settings.points_limit} points, so a bot cannot "
                         "play that side.") from None
    squadrons: tuple[str, ...] = ()
    if _has_squadrons(settings):
        cards = _cards_by_id()
        left = settings.points_limit - sum(cards[card_id].points for card_id in fleet)
        squadrons = auto_squadrons(faction, settings.points_limit, left, rules)
    lobby.seats[seat] = Seat(name=bot_name, bot=bot_name, faction=faction, fleet=fleet, squadrons=squadrons,
                             names=_unnamed(fleet), ready=True)
    _advance(lobby)


def remove_player(lobby: Lobby, host_token: str, seat: int) -> None:
    """Empty the other seat (a player who left, or a bot); the lobby waits for someone to fill it again."""
    _require_host(lobby, host_token, "Only the host can remove a player.")
    _require_open(lobby, "Players can only be removed before the game starts.")
    target = _other_seat(lobby, seat, "You cannot remove yourself.")
    if not target.taken:
        raise LobbyError("That seat is already empty.")
    lobby.seats[seat] = Seat()
    lobby.stage = Stage.LOBBY
