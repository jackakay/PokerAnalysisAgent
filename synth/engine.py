"""Plays one 6-max no-limit hold'em hand with PokerKit and simulated players."""

from __future__ import annotations

import random
import warnings
from dataclasses import dataclass, field
from functools import lru_cache

from pokerkit import Automation, Mode, NoLimitTexasHoldem, State

from .cards import beats_or_ties, postflop_strength, preflop_percentile
from .profiles import POSITIONS, Profile

warnings.filterwarnings("ignore", module="pokerkit")

AUTOMATIONS = (
    Automation.ANTE_POSTING,
    Automation.BET_COLLECTION,
    Automation.BLIND_OR_STRADDLE_POSTING,
    Automation.CARD_BURNING,
    Automation.HOLE_DEALING,
    Automation.BOARD_DEALING,
    Automation.RUNOUT_COUNT_SELECTION,
    Automation.HAND_KILLING,
    Automation.CHIPS_PUSHING,
    Automation.CHIPS_PULLING,
)
# Showing or mucking is done by hand so losers can muck, as in a real game.


@lru_cache(maxsize=None)
def make_game(small_blind: int, big_blind: int) -> NoLimitTexasHoldem:
    return NoLimitTexasHoldem(
        AUTOMATIONS,
        False,                    # ante trimming
        0,                        # antes
        (small_blind, big_blind),
        big_blind,                # min bet
        mode=Mode.CASH_GAME,
    )


@dataclass
class Mods:
    """Temporary changes to how loosely a player plays (tilt, fatigue)."""
    widen: float = 1.0
    call_adj: float = 0.0
    aggro: float = 1.0          # multiplies bluff, c-bet and barrel frequencies


@dataclass
class HandContext:
    raises: int = 0                       # preflop raises so far (the BB is not one)
    opener: int | None = None
    pf_aggressor: int | None = None
    limpers: int = 0
    street_aggressor: dict[int, int] = field(default_factory=dict)
    bb_defended_steal: set[int] = field(default_factory=set)


def _to_amount(state: State, target: float) -> int | None:
    """Clamp a raise-to amount to what is legal, or None if raising is not allowed."""
    if not state.can_complete_bet_or_raise_to():
        return None
    low = state.min_completion_betting_or_raising_to_amount
    high = state.max_completion_betting_or_raising_to_amount
    amount = int(round(target))
    # Shove instead of leaving a tiny stack behind.
    if amount >= high * 0.8:
        return high
    return max(low, min(high, amount))


def _preflop(state: State, i: int, p: Profile, ctx: HandContext, mods: Mods,
             rng: random.Random, bb: int) -> tuple[str, int | None]:
    pos = POSITIONS[i]
    hole = state.hole_cards[i]
    pct = preflop_percentile(hole)
    w = mods.widen
    to_call = state.checking_or_calling_amount
    current = max(state.bets)
    stack = state.stacks[i]

    if ctx.raises == 0:
        if pos == "BB":
            if ctx.limpers and pct <= 0.12 * w:
                return "r", _to_amount(state, bb * (3.5 + ctx.limpers))
            return "c", None
        if pct <= p.open[pos] * w:
            size = (3.0 if pos == "SB" else 2.5) + ctx.limpers
            return "r", _to_amount(state, bb * size)
        if ctx.limpers and pct <= (p.flat + p.limp) * w:
            return "c", None
        if pct <= (p.open[pos] + p.limp) * w:
            return "c", None
        return "f", None

    all_in_call = to_call >= stack

    if ctx.raises == 1:
        opener_pos = POSITIONS[ctx.opener] if ctx.opener is not None else "UTG"
        steal = opener_pos in ("CO", "BTN", "SB")
        tb = p.threebet * w * (1.3 if steal else 1.0)
        bluff_3b = steal and 0.25 < pct < 0.55 and rng.random() < p.threebet_bluff
        if (pct <= tb or bluff_3b) and not all_in_call:
            in_position = ctx.opener is not None and i > ctx.opener
            return "r", _to_amount(state, current * (3.0 if in_position else 3.8))
        if pos == "BB":
            call_range = p.bb_defend * (1.0 if steal else 0.55)
        elif pos == "SB":
            call_range = p.flat * 0.6
        else:
            call_range = p.flat
        if all_in_call:
            call_range = 0.03
        if pct <= tb + call_range * w:
            if pos == "BB" and steal:
                ctx.bb_defended_steal.add(i)
            return "c", None
        return "f", None

    if ctx.raises == 2:
        if i == ctx.opener:
            if pct <= p.fourbet * w and not all_in_call:
                return "r", _to_amount(state, current * 2.3)
            keep = p.open[pos] * (1 - p.fold_to_3bet) * w
            if pct <= max(keep, p.fourbet) and (not all_in_call or pct <= 0.04 * w):
                return "c", None
            return "f", None
        if pct <= 0.015 and not all_in_call:
            return "r", _to_amount(state, current * 2.3)
        if pct <= 0.035 * w:
            return "c", None
        return "f", None

    # Facing a 4-bet or more.
    if pct <= 0.02 * w:
        amount = _to_amount(state, state.max_completion_betting_or_raising_to_amount or 0)
        return ("r", amount) if amount and not all_in_call else ("c", None)
    if pct <= 0.035 * w and (to_call < 0.4 * stack or p.archetype in ("FISH", "MANIAC")):
        return "c", None
    return "f", None


def _postflop(state: State, i: int, p: Profile, ctx: HandContext, mods: Mods,
              rng: random.Random) -> tuple[str, int | None]:
    street = state.street_index  # 1 flop, 2 turn, 3 river
    board = list(state.get_board_cards(0))
    strength, draw = postflop_strength(list(state.hole_cards[i]), board)
    to_call = state.checking_or_calling_amount
    pot = state.total_pot_amount
    active = sum(state.statuses)
    multiway = active > 2
    current = max(state.bets)

    if to_call == 0:
        value_thr = p.value_thr + (0.05 if multiway else 0.0)
        if (street == 2 and ctx.street_aggressor.get(1) == i
                and "turn_giveup" in p.leaks):
            value_thr = max(value_thr, 0.72)
        if strength >= value_thr:
            prob = 0.85
            size = 0.75 if street == 3 else 0.65
        else:
            if street == 1 and ctx.pf_aggressor == i:
                prob = p.cbet
            elif street >= 2 and ctx.street_aggressor.get(street - 1) == i:
                prob = p.barrel * (1.3 if draw else 1.0)
            else:
                prob = p.bluff * (1.6 if draw else 1.0)
            if multiway:
                prob *= 0.5
            prob = min(1.0, prob * mods.aggro)
            size = rng.choice((0.33, 0.5, 0.66))
        if rng.random() < prob:
            amount = _to_amount(state, pot * size)
            if amount:
                return "r", amount
        return "c", None

    pot_odds = to_call / (pot + to_call)
    base = 0.15 if street == 1 else 0.22
    required = base + 0.75 * pot_odds + p.call_adj + mods.call_adj
    if street == 3:
        required += p.river_call_adj
        if "river_overcall" in p.leaks:
            required = min(required, 0.27)
    leaky_bb = (street == 1 and i in ctx.bb_defended_steal
                and "bb_overdefend_then_fold" in p.leaks)
    if leaky_bb:
        required = max(required, 0.58)

    if strength >= p.raise_thr and rng.random() < 0.65:
        amount = _to_amount(state, current * 3)
        if amount:
            return "r", amount
    if draw and street == 1 and rng.random() < p.semibluff * 0.4:
        amount = _to_amount(state, current * 3)
        if amount:
            return "r", amount
    if strength >= required or (draw and street < 3 and pot_odds <= 0.33):
        return "c", None
    if (street == 1 and pot_odds <= 0.26 and not leaky_bb
            and rng.random() < p.float_flop):
        return "c", None
    return "f", None


def _showdown(state: State) -> None:
    """Show if you can win (or anyone is all in), muck otherwise."""
    best = None
    board = list(state.get_board_cards(0))
    all_in = any(s == 0 for s, active in zip(state.stacks, state.statuses) if active)
    while state.can_show_or_muck_hole_cards():
        i = state.showdown_index
        if len(board) < 5:
            # All in before the river: hands are tabled before the runout.
            state.show_or_muck_hole_cards(True)
            continue
        wins, hand = beats_or_ties(list(state.hole_cards[i]), board, best)
        if wins or all_in:
            state.show_or_muck_hole_cards(True)
            if best is None or hand > best:
                best = hand
        else:
            state.show_or_muck_hole_cards(False)


def play_hand(stacks: list[int], profiles: list[Profile], mods: list[Mods],
              blinds: tuple[int, int], rng: random.Random) -> State:
    """Play one hand. Players are in PHH order: SB, BB, UTG, HJ, CO, BTN."""
    game = make_game(*blinds)
    # PokerKit shuffles with the global `random` module; seed it so a run is reproducible.
    random.seed(rng.getrandbits(64))
    state = game(tuple(stacks), len(stacks))
    ctx = HandContext()
    bb = blinds[1]

    while state.status:
        if state.can_show_or_muck_hole_cards():
            _showdown(state)
            continue
        i = state.actor_index
        if i is None:
            break
        if state.street_index == 0:
            kind, amount = _preflop(state, i, profiles[i], ctx, mods[i], rng, bb)
        else:
            kind, amount = _postflop(state, i, profiles[i], ctx, mods[i], rng)

        if kind == "r" and amount:
            if state.street_index == 0:
                ctx.raises += 1
                ctx.pf_aggressor = i
                if ctx.opener is None:
                    ctx.opener = i
            else:
                ctx.street_aggressor[state.street_index] = i
            state.complete_bet_or_raise_to(amount)
        elif kind == "f" and state.can_fold() and state.checking_or_calling_amount:
            state.fold()
        else:
            if state.street_index == 0 and ctx.raises == 0 and POSITIONS[i] != "BB":
                ctx.limpers += 1
            state.check_or_call()
    return state
