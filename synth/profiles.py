"""Player profiles: opponent archetypes and the hero, with planted leaks."""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

POSITIONS = ("SB", "BB", "UTG", "HJ", "CO", "BTN")  # PHH order p1..p6


@dataclass(frozen=True)
class Profile:
    archetype: str
    # Preflop: share of hands (0..1 percentile) played in each spot.
    open: dict[str, float]
    limp: float = 0.0           # open-limp range (fish), on top of raising range
    flat: float = 0.08          # call an open (not in the blinds)
    bb_defend: float = 0.30     # BB calls a late-position steal
    threebet: float = 0.06
    threebet_bluff: float = 0.03  # chance to 3-bet a mid-strength hand vs a steal
    fold_to_3bet: float = 0.55
    fourbet: float = 0.025
    # Postflop
    value_thr: float = 0.55     # bet for value at or above this strength
    raise_thr: float = 0.82     # raise a bet at or above this strength
    cbet: float = 0.65
    barrel: float = 0.45        # bet turn/river after betting the last street
    bluff: float = 0.25         # stab when checked to without the initiative
    semibluff: float = 0.25     # raise a flop bet with a strong draw
    float_flop: float = 0.35    # call a small flop bet with air, planning to bluff later
    call_adj: float = 0.0       # negative = calls lighter
    river_call_adj: float = 0.0
    leaks: frozenset[str] = field(default_factory=frozenset)


ARCHETYPES: dict[str, Profile] = {
    "TAG": Profile(
        "TAG",
        open={"UTG": 0.14, "HJ": 0.18, "CO": 0.26, "BTN": 0.42, "SB": 0.36, "BB": 0.0},
    ),
    "LAG": Profile(
        "LAG",
        open={"UTG": 0.18, "HJ": 0.24, "CO": 0.33, "BTN": 0.55, "SB": 0.45, "BB": 0.0},
        flat=0.10, bb_defend=0.38, threebet=0.10, threebet_bluff=0.07,
        fold_to_3bet=0.45, value_thr=0.50, cbet=0.75, barrel=0.55, bluff=0.35,
        semibluff=0.40, float_flop=0.45, call_adj=-0.03,
    ),
    "NIT": Profile(
        "NIT",
        open={"UTG": 0.10, "HJ": 0.12, "CO": 0.17, "BTN": 0.25, "SB": 0.20, "BB": 0.0},
        flat=0.05, bb_defend=0.20, threebet=0.035, threebet_bluff=0.0,
        fold_to_3bet=0.70, value_thr=0.60, cbet=0.55, barrel=0.30, bluff=0.12,
        semibluff=0.10, float_flop=0.15, call_adj=0.05,
    ),
    "FISH": Profile(
        "FISH",
        open={"UTG": 0.08, "HJ": 0.09, "CO": 0.11, "BTN": 0.15, "SB": 0.10, "BB": 0.0},
        limp=0.40, flat=0.30, bb_defend=0.55, threebet=0.03, threebet_bluff=0.0,
        fold_to_3bet=0.35, value_thr=0.62, raise_thr=0.90, cbet=0.40, barrel=0.25,
        bluff=0.10, semibluff=0.05, float_flop=0.45, call_adj=-0.16, river_call_adj=-0.05,
    ),
    "MANIAC": Profile(
        "MANIAC",
        open={"UTG": 0.35, "HJ": 0.40, "CO": 0.50, "BTN": 0.70, "SB": 0.60, "BB": 0.0},
        flat=0.20, bb_defend=0.50, threebet=0.18, threebet_bluff=0.15,
        fold_to_3bet=0.30, fourbet=0.06, value_thr=0.45, raise_thr=0.70,
        cbet=0.85, barrel=0.70, bluff=0.55, semibluff=0.60, float_flop=0.50, call_adj=-0.08,
    ),
}

# Share of each archetype in the player pool, by stake. Higher stakes are tougher.
POOL_MIX: dict[str, dict[str, float]] = {
    "NL10": {"FISH": 0.35, "TAG": 0.35, "NIT": 0.15, "LAG": 0.10, "MANIAC": 0.05},
    "NL25": {"FISH": 0.25, "TAG": 0.40, "NIT": 0.18, "LAG": 0.13, "MANIAC": 0.04},
    "NL50": {"FISH": 0.15, "TAG": 0.47, "NIT": 0.15, "LAG": 0.20, "MANIAC": 0.03},
}


def jitter(profile: Profile, rng: random.Random, amount: float = 0.15) -> Profile:
    """Give an individual player their own slightly different tendencies."""
    def j(x: float) -> float:
        return max(0.0, min(1.0, x * rng.uniform(1 - amount, 1 + amount)))

    return replace(
        profile,
        open={k: j(v) for k, v in profile.open.items()},
        limp=j(profile.limp), flat=j(profile.flat), bb_defend=j(profile.bb_defend),
        threebet=j(profile.threebet), fold_to_3bet=j(profile.fold_to_3bet),
        cbet=j(profile.cbet), barrel=j(profile.barrel), bluff=j(profile.bluff),
    )


# --------------------------------------------------------------------------
# Hero
# --------------------------------------------------------------------------

# Each leak: what the hero does wrong, and what an analysis should be able to find.
LEAKS: dict[str, dict[str, str]] = {
    "bb_overdefend_then_fold": {
        "description": "Defends the big blind far too wide against CO/BTN/SB steals, "
                       "then folds to a flop c-bet unless the hand connects well.",
        "signature": "High BB VPIP vs late-position opens, high fold-to-flop-cbet in "
                     "those pots, BB loses much more than a typical player (bb/100).",
    },
    "folds_too_much_to_3bet": {
        "description": "Opens a normal range but folds about 75% of it to a 3-bet.",
        "signature": "Fold to 3-bet ~70-80% (typical winning range ~50-60%).",
    },
    "turn_giveup": {
        "description": "C-bets the flop often but rarely fires a second barrel on the turn.",
        "signature": "Flop c-bet ~70%, turn c-bet (after flop c-bet) ~20-25%.",
    },
    "river_overcall": {
        "description": "Calls river bets with weak bluff-catchers (any pair, regardless of bet size).",
        "signature": "High river call frequency, low won-at-showdown after calling "
                     "the river, large river losses.",
    },
    "tilt_after_big_loss": {
        "description": "After losing 60bb+ in a hand, plays far looser and spewier for the next 40 hands.",
        "signature": "VPIP/PFR, bluff frequency and losses spike in the 40 hands after a 60bb+ loss.",
    },
    "late_night_sessions": {
        "description": "Plays looser and calls more in sessions starting between 23:00 and 04:00.",
        "signature": "Worse bb/100 and higher VPIP in late-night sessions.",
    },
}

HERO = Profile(
    "HERO",
    open={"UTG": 0.15, "HJ": 0.19, "CO": 0.27, "BTN": 0.46, "SB": 0.38, "BB": 0.0},
    flat=0.07,
    bb_defend=0.62,          # leak: bb_overdefend_then_fold (a good default is ~0.35)
    threebet=0.075, threebet_bluff=0.04,
    fold_to_3bet=0.76,       # leak: folds_too_much_to_3bet (good default ~0.55)
    fourbet=0.03,
    value_thr=0.54, raise_thr=0.82,
    cbet=0.72,
    barrel=0.15,             # leak: turn_giveup (good default ~0.45)
    bluff=0.22, semibluff=0.30,
    call_adj=0.0,
    river_call_adj=0.0,      # leak river_overcall: calls any pair on the river (engine)
    leaks=frozenset(LEAKS),
)

TILT_TRIGGER_BB = 60
TILT_HANDS = 40
TILT_MODS = {"widen": 1.8, "call_adj": -0.15, "aggro": 2.0}
LATE_NIGHT_MODS = {"widen": 1.3, "call_adj": -0.07, "aggro": 1.3}


# --------------------------------------------------------------------------
# Synthetic screen names (made up, not real players)
# --------------------------------------------------------------------------

_A = ["River", "Lucky", "Silent", "Pocket", "Iron", "Velvet", "Crimson", "Lazy",
      "Turbo", "Frosty", "Golden", "Shadow", "Captain", "Mighty", "Rusty", "Sneaky",
      "Wild", "Cosmic", "Salty", "Midnight", "Copper", "Polar", "Electric", "Hidden"]
_B = ["Rat", "Shark", "Donk", "Ace", "Fox", "Owl", "Grinder", "Monk", "Tiger",
      "Wizard", "Badger", "Pilot", "Falcon", "Mole", "Viking", "Panda", "Raven",
      "Goat", "Bandit", "Comet", "Nomad", "Walrus", "Hawk", "Otter"]


def make_names(rng: random.Random, count: int, taken: set[str]) -> list[str]:
    names: list[str] = []
    while len(names) < count:
        style = rng.random()
        a, b = rng.choice(_A), rng.choice(_B)
        if style < 0.4:
            name = f"{a}{b}{rng.randint(1, 99)}"
        elif style < 0.7:
            name = f"{a.lower()}_{b.lower()}"
        else:
            name = f"{b}{a}{rng.randint(1970, 2005)}"
        if name not in taken:
            taken.add(name)
            names.append(name)
    return names
