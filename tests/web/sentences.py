"""What every refusal a player reads must be: a whole sentence, as written, with nothing for the page to mend."""

from __future__ import annotations

ENDS = ".!?"
OPENING_QUOTES = "'\""  # a sentence may begin with a quoted name: ``'Empire' is not a side in this game.``


def is_sentence(text: object) -> bool:
    """Whether ``text`` begins with a capital (or a quoted name) and ends with a full stop, with no outer blanks."""
    if not isinstance(text, str) or not text or text != text.strip():
        return False
    return (text[0].isupper() or text[0] in OPENING_QUOTES) and text[-1] in ENDS
