"""Card helpers: preflop hand rankings and a fast postflop strength estimate.

The strength numbers are heuristics, not equities. They only need to be good
enough for simulated players to make plausible decisions.
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache
from itertools import combinations

from pokerkit import Card, Label, StandardHighHand

RANKS = "23456789TJQKA"
SUITS = "cdhs"


def rank_value(card: Card) -> int:
    """2..14"""
    return RANKS.index(card.rank.value) + 2


# --------------------------------------------------------------------------
# Preflop
# --------------------------------------------------------------------------

def _chen(r1: int, r2: int, suited: bool) -> float:
    """Chen formula score for a starting hand (r1 >= r2, ranks 2..14)."""
    high_points = {14: 10, 13: 8, 12: 7, 11: 6}
    score = high_points.get(r1, r1 / 2)
    if r1 == r2:
        return max(score * 2, 5)
    if suited:
        score += 2
    gap = r1 - r2 - 1
    score -= {0: 0, 1: 1, 2: 2, 3: 4}.get(gap, 5)
    if gap <= 1 and r1 < 12:
        score += 1
    return score


def hand_class(r1: int, r2: int, suited: bool) -> str:
    hi, lo = max(r1, r2), min(r1, r2)
    name = RANKS[hi - 2] + RANKS[lo - 2]
    if hi == lo:
        return name
    return name + ("s" if suited else "o")


@lru_cache(maxsize=1)
def preflop_percentiles() -> dict[str, float]:
    """Map hand class (e.g. 'AKs') to the share of combos at least as strong.

    0.0 is the best hand (AA), 1.0 the worst (32o). A player who plays the
    top 20% of hands plays every class whose percentile is <= 0.20.
    """
    classes: dict[str, tuple[float, int]] = {}
    for r1 in range(2, 15):
        for r2 in range(2, r1 + 1):
            for suited in ((False,) if r1 == r2 else (True, False)):
                combos = 6 if r1 == r2 else (4 if suited else 12)
                # Small tiebreak on raw card ranks keeps the order stable.
                key = _chen(r1, r2, suited) + (r1 + r2) / 1000
                classes[hand_class(r1, r2, suited)] = (key, combos)

    ordered = sorted(classes.items(), key=lambda kv: -kv[1][0])
    total = 1326
    seen = 0
    result: dict[str, float] = {}
    for name, (_, combos) in ordered:
        seen += combos
        result[name] = seen / total
    return result


def preflop_percentile(hole: list[Card]) -> float:
    r1, r2 = rank_value(hole[0]), rank_value(hole[1])
    suited = hole[0].suit == hole[1].suit
    return preflop_percentiles()[hand_class(r1, r2, suited)]


# --------------------------------------------------------------------------
# Postflop
# --------------------------------------------------------------------------

def _best_hand(cards: list[Card]) -> StandardHighHand:
    return max(StandardHighHand(combo) for combo in combinations(cards, 5))


def _draws(hole: list[Card], board: list[Card]) -> tuple[bool, bool, bool]:
    """(flush_draw, open_ended, gutshot) that use at least one hole card."""
    cards = hole + board
    suit_counts = Counter(c.suit for c in cards)
    flush_draw = any(
        n == 4 and any(h.suit == s for h in hole) for s, n in suit_counts.items()
    )

    def with_low_ace(values: set[int]) -> set[int]:
        return values | {1} if 14 in values else values

    ranks = with_low_ace({rank_value(c) for c in cards})
    hole_ranks = with_low_ace({rank_value(c) for c in hole})

    # Open-ended: four in a row with a live card on both ends (2..13 start/end).
    open_ended = any(
        set(range(low, low + 4)) <= ranks
        and set(range(low, low + 4)) & hole_ranks
        for low in range(2, 11)
    )
    # Gutshot: four of any five-rank window.
    gutshot = any(
        len(set(range(low, low + 5)) & ranks) == 4
        and set(range(low, low + 5)) & ranks & hole_ranks
        for low in range(1, 11)
    )
    return flush_draw, open_ended, gutshot and not open_ended


def postflop_strength(hole: list[Card], board: list[Card]) -> tuple[float, bool]:
    """Return (strength 0..1, has_strong_draw).

    Strength roughly orders hands: air < weak pair < top pair < overpair <
    two pair < sets < straights and better. Hands where the board does all
    the work are scored low.
    """
    hand = _best_hand(hole + board)
    label = hand.entry.label
    board_vals = sorted((rank_value(c) for c in board), reverse=True)
    hole_vals = sorted((rank_value(c) for c in hole), reverse=True)
    board_counts = Counter(board_vals)
    pocket_pair = hole_vals[0] == hole_vals[1]

    playing_board = False
    if len(board) == 5:
        playing_board = _best_hand(board).entry.index == hand.entry.index

    if playing_board:
        strength = 0.08
    elif label == Label.HIGH_CARD:
        overcards = sum(v > board_vals[0] for v in hole_vals)
        strength = 0.05 + 0.04 * overcards
    elif label == Label.ONE_PAIR:
        if pocket_pair:
            r = hole_vals[0]
            if r > board_vals[0]:
                strength = 0.68 + (0.06 if r >= 12 else 0.0)
            elif r > board_vals[min(1, len(board_vals) - 1)]:
                strength = 0.40
            else:
                strength = 0.28
        else:
            paired = [v for v in hole_vals if v in board_counts]
            if not paired:
                # Pair is on the board only.
                strength = 0.08 + 0.03 * sum(v > board_vals[0] for v in hole_vals)
            else:
                p = paired[0]
                kicker = [v for v in hole_vals if v != p]
                kicker_bonus = (kicker[0] / 14) * 0.08 if kicker else 0.0
                unique_board = sorted(set(board_vals), reverse=True)
                if p == unique_board[0]:
                    strength = 0.54 + kicker_bonus
                elif len(unique_board) > 1 and p == unique_board[1]:
                    strength = 0.40
                else:
                    strength = 0.30
    elif label == Label.TWO_PAIR:
        hole_hits = sum(1 for v in set(hole_vals) if v in board_counts)
        if hole_hits == 2 and not pocket_pair:
            strength = 0.80
        elif pocket_pair and hole_vals[0] > board_vals[0]:
            strength = 0.70
        else:
            strength = 0.58
    elif label == Label.THREE_OF_A_KIND:
        if pocket_pair and hole_vals[0] in board_counts:
            strength = 0.88
        elif any(v in board_counts for v in hole_vals):
            strength = 0.78
        else:
            strength = 0.15
    elif label == Label.STRAIGHT:
        strength = 0.89
    elif label == Label.FLUSH:
        strength = 0.92
    elif label == Label.FULL_HOUSE:
        strength = 0.95
    else:
        strength = 0.99

    has_draw = False
    if len(board) < 5 and label < Label.STRAIGHT:
        flush_draw, open_ended, gutshot = _draws(hole, board)
        bonus = 0.14 * flush_draw + 0.11 * open_ended + 0.04 * gutshot
        strength = min(strength + bonus, 0.86)
        has_draw = flush_draw or open_ended

    return strength, has_draw


def beats_or_ties(hole: list[Card], board: list[Card], other: StandardHighHand | None) -> tuple[bool, StandardHighHand]:
    hand = _best_hand(hole + board)
    return (other is None or hand >= other), hand
