"""« auto tag » (#40): the tags a new card should have, guessed from the
cards of the same file that look like it — no model, no network.

A card's words (3 letters or more, accents and case ignored, common words
left out) are compared with those of every tagged card; the tags of the
closest ones vote, weighted by how close they are. A tag wins when it
gets at least half the best vote. (Training a real model on all the idea
files of the computer is an idea for later, see idee.md.)
"""
from __future__ import annotations

import math
import re
import unicodedata

from .model import Card

STOP = set("""
les des une pour dans avec sur par pas plus que qui quoi est sont ont aux ces son ses leur
mais ou donc car cette cet tout tous toute faire fait peut etre avoir comme quand elle ils
the and for with that this from are was not but have has can will into when then than
""".split())
WORD = re.compile(r"[a-z0-9]{3,}")
NEAREST = 5          # the closest cards that vote
MAX_TAGS = 3


def words(text: str) -> set[str]:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"\(#\d+\)|#\d+|[@*][\w-]+", " ", t)     # issues, tags, milestones: not words
    return {w for w in WORD.findall(t) if w not in STOP}


def suggest(text: str, cards: list[Card], skip: set[str] | None = None) -> list[str]:
    """The tags to add to ``text`` (the ones it has already left out), best first."""
    have = {t.lower() for t in re.findall(r"(?<!\S)@([\w-]+)", text)} | {t.lower() for t in (skip or set())}
    mine = words(text)
    if not mine:
        return []
    scored = []
    for c in cards:
        if not c.tags:
            continue
        theirs = words(c.text + " " + " ".join(c.notes))
        common = len(mine & theirs)
        if common:
            scored.append((common / math.sqrt(len(mine) * len(theirs)), c))
    scored.sort(key=lambda sc: -sc[0])
    votes: dict[str, float] = {}
    for sim, c in scored[:NEAREST]:
        for t in dict.fromkeys(c.tags):
            if t.lower() not in have:
                votes[t] = votes.get(t, 0.0) + sim
    if not votes:
        return []
    best = max(votes.values())
    return [t for t, v in sorted(votes.items(), key=lambda kv: -kv[1]) if v >= best / 2][:MAX_TAGS]
