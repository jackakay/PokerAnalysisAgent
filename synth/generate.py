"""Generate a synthetic poker career as PHH files.

Usage:
    python -m synth.generate --hands 30000 --seed 7 --out data/synthetic

Writes one .phhs file per session (each file holds many hands), plus
ground_truth.json describing the hero, the planted leaks and the opponents.
Only the hero's hole cards are visible, plus cards shown at showdown, just
like a real hand history downloaded from a poker site.
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from pokerkit import HandHistory

from .engine import Mods, make_game, play_hand
from .profiles import (
    ARCHETYPES, HERO, LATE_NIGHT_MODS, LEAKS, POOL_MIX, TILT_HANDS, TILT_MODS,
    TILT_TRIGGER_BB, Profile, jitter, make_names,
)

STAKES: dict[str, tuple[int, int]] = {   # blinds in cents
    "NL10": (5, 10),
    "NL25": (10, 25),
    "NL50": (25, 50),
}
STAKE_ORDER = list(STAKES)
SEAT_COUNT = 6
VENUE = "Synthetic"
HERO_NAME = "SynthHero"


@dataclass
class Opponent:
    name: str
    profile: Profile


@dataclass
class Occupant:
    name: str
    profile: Profile
    stack: int
    is_hero: bool = False
    hands_left: int = 10**9     # hands until this opponent leaves the table


@dataclass
class Totals:
    hands: int = 0
    net: int = 0                # cents
    net_bb: float = 0.0


@dataclass
class Summary:
    by_stake: dict[str, Totals] = field(default_factory=dict)
    tilt_hands: int = 0
    tilt_net_bb: float = 0.0
    late_night_sessions: int = 0
    late_night_hands: int = 0
    late_night_net_bb: float = 0.0
    sessions: int = 0


def build_pools(rng: random.Random, per_stake: int = 60) -> dict[str, list[Opponent]]:
    taken = {HERO_NAME}
    pools: dict[str, list[Opponent]] = {}
    for stake, mix in POOL_MIX.items():
        names = make_names(rng, per_stake, taken)
        kinds = rng.choices(list(mix), weights=list(mix.values()), k=per_stake)
        pools[stake] = [Opponent(n, jitter(ARCHETYPES[k], rng)) for n, k in zip(names, kinds)]
    return pools


def pick_stake(progress: float, rng: random.Random) -> str:
    """Move up in stakes over the career, with occasional shots and step-downs."""
    base = 0 if progress < 0.35 else (1 if progress < 0.70 else 2)
    roll = rng.random()
    if roll < 0.10 and base < 2:
        base += 1
    elif roll < 0.18 and base > 0:
        base -= 1
    return STAKE_ORDER[base]


def session_start(day: datetime, rng: random.Random) -> datetime:
    if rng.random() < 0.22:   # late-night session
        hour = rng.choice([23, 0, 1, 2])
        if hour < 12:
            day += timedelta(days=1)
    else:
        hour = rng.choice([13, 15, 17, 18, 19, 19, 20, 20, 21, 21, 22])
    return day.replace(hour=hour, minute=rng.randrange(60), second=rng.randrange(60))


def is_late_night(start: datetime) -> bool:
    return start.hour >= 23 or start.hour < 4


def new_opponent(pool: list[Opponent], seated: set[str], bb: int, rng: random.Random) -> Occupant:
    opp = rng.choice([o for o in pool if o.name not in seated])
    buy_in = int(bb * rng.choice([40, 60, 80, 100, 100, 100, 100, 120, 150, 200]))
    return Occupant(opp.name, opp.profile, buy_in, hands_left=rng.randint(30, 250))


def play_session(start: datetime, stake: str, n_hands: int, hand_no: int,
                 pools: dict[str, list[Opponent]], rng: random.Random,
                 hero_state: dict, summary: Summary, table_no: int) -> tuple[list[HandHistory], int]:
    sb, bb = STAKES[stake]
    pool = pools[stake]
    late = is_late_night(start)

    # Physical seats 1..6.
    seats: dict[int, Occupant] = {}
    hero_seat = rng.randint(1, SEAT_COUNT)
    seats[hero_seat] = Occupant(HERO_NAME, HERO, 100 * bb, is_hero=True)
    for s in range(1, SEAT_COUNT + 1):
        if s not in seats:
            seats[s] = new_opponent(pool, {o.name for o in seats.values()}, bb, rng)

    button = rng.randint(1, SEAT_COUNT)
    clock = start
    table = f"{VENUE} {stake} #{table_no}"
    histories: list[HandHistory] = []

    for _ in range(n_hands):
        # Table changes: players leave or rebuy between hands.
        for s, occ in list(seats.items()):
            if occ.is_hero:
                if occ.stack < 100 * bb:
                    occ.stack = 100 * bb          # auto top-up
                continue
            occ.hands_left -= 1
            if occ.hands_left <= 0 or occ.stack < 15 * bb:
                if occ.stack < 15 * bb and rng.random() < 0.6:
                    occ.stack = 100 * bb          # rebuy
                else:
                    seats[s] = new_opponent(pool, {o.name for o in seats.values()}, bb, rng)

        button = button % SEAT_COUNT + 1
        order = [(button + k) % SEAT_COUNT + 1 for k in range(SEAT_COUNT)]  # SB first
        occs = [seats[s] for s in order]

        tilted = hero_state["tilt_left"] > 0
        mods = []
        for occ in occs:
            m = Mods()
            if occ.is_hero:
                if tilted:
                    m.widen *= TILT_MODS["widen"]
                    m.call_adj += TILT_MODS["call_adj"]
                    m.aggro *= TILT_MODS["aggro"]
                if late:
                    m.widen *= LATE_NIGHT_MODS["widen"]
                    m.call_adj += LATE_NIGHT_MODS["call_adj"]
                    m.aggro *= LATE_NIGHT_MODS["aggro"]
            mods.append(m)

        starting = [o.stack for o in occs]
        state = play_hand(starting, [o.profile for o in occs], mods, (sb, bb), rng)
        finishing = list(state.stacks)
        for occ, st in zip(occs, finishing):
            occ.stack = st

        hero_idx = next(k for k, o in enumerate(occs) if o.is_hero)
        hero_net = finishing[hero_idx] - starting[hero_idx]
        hero_bb = hero_net / bb

        totals = summary.by_stake.setdefault(stake, Totals())
        totals.hands += 1
        totals.net += hero_net
        totals.net_bb += hero_bb
        if tilted:
            summary.tilt_hands += 1
            summary.tilt_net_bb += hero_bb
            hero_state["tilt_left"] -= 1
        if late:
            summary.late_night_hands += 1
            summary.late_night_net_bb += hero_bb
        if hero_bb <= -TILT_TRIGGER_BB:
            hero_state["tilt_left"] = TILT_HANDS

        hh = HandHistory.from_game_state(
            make_game(sb, bb), state,
            venue=VENUE, table=table, hand=hand_no,
            year=clock.year, month=clock.month, day=clock.day, time=clock.time(),
            time_zone="UTC", currency="USD",
            seats=order, seat_count=SEAT_COUNT,
            players=[o.name for o in occs],
            finishing_stacks=finishing,
        )
        hh.actions = censor(hh.actions, hero_idx)
        histories.append(hh)

        hand_no += 1
        clock += timedelta(seconds=rng.randint(25, 90))

    return histories, hand_no


def censor(actions: list[str], hero_idx: int) -> list[str]:
    """Hide opponents' hole cards unless they showed them at showdown."""
    hero_tag = f"p{hero_idx + 1}"
    out = []
    for action in actions:
        parts = action.split()
        if parts[:2] == ["d", "dh"] and parts[2] != hero_tag:
            action = f"d dh {parts[2]} " + "??" * (len(parts[3]) // 2)
        out.append(action)
    return out


def generate(target_hands: int, seed: int, out: Path, start: datetime, months: int) -> Summary:
    rng = random.Random(seed)
    pools = build_pools(rng)
    sessions_dir = out / "sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)
    for old in sessions_dir.glob("*.phhs"):
        old.unlink()

    end = start + timedelta(days=30 * months)
    span_days = (end - start).days
    avg_session = 280
    session_count = max(1, round(target_hands / avg_session))
    days = sorted(rng.randrange(span_days) for _ in range(session_count))

    summary = Summary()
    hero_state = {"tilt_left": 0}
    hand_no = 300_000_000_001
    played = 0

    for k, day_offset in enumerate(days):
        remaining = target_hands - played
        if remaining <= 0:
            break
        left_sessions = session_count - k
        n = remaining if left_sessions == 1 else max(60, min(remaining, int(rng.gauss(avg_session, 90))))
        when = session_start(start + timedelta(days=day_offset), rng)
        stake = pick_stake(day_offset / span_days, rng)

        histories, hand_no = play_session(when, stake, n, hand_no, pools, rng,
                                          hero_state, summary, table_no=k + 1)
        name = f"{when:%Y-%m-%d_%H%M}_{stake}.phhs"
        with open(sessions_dir / name, "wb") as fp:
            HandHistory.dump_all(histories, fp)

        played += n
        summary.sessions += 1
        if is_late_night(when):
            summary.late_night_sessions += 1
        print(f"\r{played}/{target_hands} hands, {summary.sessions} sessions", end="", flush=True)
    print()

    write_ground_truth(out, seed, pools, summary)
    return summary


def write_ground_truth(out: Path, seed: int, pools: dict[str, list[Opponent]], summary: Summary) -> None:
    def profile_dict(p: Profile) -> dict:
        d = asdict(p)
        d["leaks"] = sorted(p.leaks)
        return d

    by_stake = {
        stake: {
            "hands": t.hands,
            "net_usd": round(t.net / 100, 2),
            "net_bb": round(t.net_bb, 1),
            "bb_per_100": round(100 * t.net_bb / t.hands, 2) if t.hands else None,
        }
        for stake, t in summary.by_stake.items()
    }
    truth = {
        "about": "Ground truth for a synthetic career. Use it to check whether "
                 "the analysis agent finds the planted leaks. Do not give it to the agent.",
        "seed": seed,
        "hero": HERO_NAME,
        "venue": VENUE,
        "amounts": "All chip amounts in the PHH files are in US cents.",
        "game": "6-max no-limit hold'em cash, 100bb buy-in, hero auto tops up to 100bb, no rake.",
        "stakes": {k: {"small_blind": v[0], "big_blind": v[1]} for k, v in STAKES.items()},
        "leaks": LEAKS,
        "leak_parameters": {
            "tilt": {"trigger_loss_bb": TILT_TRIGGER_BB, "hands": TILT_HANDS, **TILT_MODS},
            "late_night": {"hours": "23:00-03:59", **LATE_NIGHT_MODS},
        },
        "hero_profile": profile_dict(HERO),
        "results": {
            "sessions": summary.sessions,
            "by_stake": by_stake,
            "tilt_hands": summary.tilt_hands,
            "tilt_bb_per_100": round(100 * summary.tilt_net_bb / summary.tilt_hands, 2) if summary.tilt_hands else None,
            "late_night_sessions": summary.late_night_sessions,
            "late_night_hands": summary.late_night_hands,
            "late_night_bb_per_100": round(100 * summary.late_night_net_bb / summary.late_night_hands, 2) if summary.late_night_hands else None,
        },
        "opponents": {
            stake: [{"name": o.name, "archetype": o.profile.archetype} for o in pool]
            for stake, pool in pools.items()
        },
    }
    (out / "ground_truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hands", type=int, default=30_000, help="total hands to generate")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--start", default="2025-07-01", help="first day of the career (YYYY-MM-DD)")
    parser.add_argument("--months", type=int, default=18)
    args = parser.parse_args()

    summary = generate(args.hands, args.seed, args.out,
                       datetime.fromisoformat(args.start), args.months)
    total_hands = sum(t.hands for t in summary.by_stake.values())
    total_bb = sum(t.net_bb for t in summary.by_stake.values())
    print(f"Wrote {total_hands} hands in {summary.sessions} sessions to {args.out}")
    for stake in STAKE_ORDER:
        t = summary.by_stake.get(stake)
        if t:
            print(f"  {stake}: {t.hands:>6} hands, {100 * t.net_bb / t.hands:+.1f} bb/100, ${t.net / 100:+.2f}")
    if total_hands:
        print(f"  Overall: {100 * total_bb / total_hands:+.1f} bb/100")


if __name__ == "__main__":
    main()
