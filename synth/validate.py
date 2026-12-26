"""Check generated PHH files and measure whether the planted leaks show up.

Usage:
    python -m synth.validate data/synthetic

1. Reloads every hand with PokerKit and replays it, checking that the final
   stacks match the recorded finishing_stacks.
2. Computes hero and opponent-pool stats straight from the action lines,
   so you can compare them with the leak signatures in ground_truth.json.
"""

from __future__ import annotations

import argparse
import json
import warnings
from collections import defaultdict
from pathlib import Path

from pokerkit import HandHistory

from .profiles import POSITIONS

warnings.filterwarnings("ignore", module="pokerkit")


class Counter2:
    """Counts hits out of opportunities."""

    def __init__(self) -> None:
        self.hit: dict[str, int] = defaultdict(int)
        self.opp: dict[str, int] = defaultdict(int)

    def add(self, key: str, hit: bool) -> None:
        self.opp[key] += 1
        self.hit[key] += hit

    def pct(self, key: str) -> str:
        n = self.opp[key]
        return f"{100 * self.hit[key] / n:5.1f}% (n={n})" if n else "   - "


def analyse_hand(hh: HandHistory, player: int, c: Counter2, net: dict[str, float]) -> None:
    """Update counters for one player (0-based PHH index) in one hand."""
    me = f"p{player + 1}"
    pos = POSITIONS[player]
    bb = hh.blinds_or_straddles[1]
    actions = [a.split() for a in hh.actions if not a.startswith("d dh")]

    street = 0
    raises = 0
    opener = None
    pf_aggr = None
    i_vpip = i_pfr = False
    faced_3bet_as_opener = None
    bb_vs_steal = None
    flop_cbet = None          # True/False if had the chance
    faced_flop_cbet_after_bb_defend = None
    turn_barrel = None
    bet_this_street: dict[int, str | None] = defaultdict(lambda: None)
    river_call = None

    for a in actions:
        if a[0] == "d":
            street += 1
            continue
        actor, kind = a[0], a[1]
        if street == 0:
            if actor == me:
                if kind == "cbr":
                    i_vpip = i_pfr = True
                elif kind == "cc" and not (pos == "BB" and raises == 0):
                    i_vpip = True
                if raises == 2 and opener == me and faced_3bet_as_opener is None:
                    faced_3bet_as_opener = kind == "f"
                if (pos == "BB" and raises == 1 and opener is not None
                        and POSITIONS[int(opener[1:]) - 1] in ("CO", "BTN", "SB")
                        and bb_vs_steal is None):
                    bb_vs_steal = kind != "f"
            if kind == "cbr":
                raises += 1
                pf_aggr = actor
                if opener is None:
                    opener = actor
        else:
            if actor == me and kind != "sm":
                no_bet_yet = bet_this_street[street] is None
                if street == 1 and pf_aggr == me and no_bet_yet and flop_cbet is None:
                    flop_cbet = kind == "cbr"
                if (street == 2 and no_bet_yet and bet_this_street[1] == me
                        and pf_aggr == me and turn_barrel is None):
                    turn_barrel = kind == "cbr"
                if (street == 1 and bb_vs_steal and not no_bet_yet
                        and bet_this_street[1] == pf_aggr
                        and faced_flop_cbet_after_bb_defend is None):
                    faced_flop_cbet_after_bb_defend = kind == "f"
                if street == 3 and not no_bet_yet and river_call is None and kind != "cbr":
                    river_call = kind == "cc"
            if kind == "cbr" and street > 0:
                bet_this_street[street] = actor

    c.add("VPIP", i_vpip)
    c.add("PFR", i_pfr)
    c.add(f"VPIP {pos}", i_vpip)
    if faced_3bet_as_opener is not None:
        c.add("Fold to 3-bet", faced_3bet_as_opener)
    if bb_vs_steal is not None:
        c.add("BB defend vs steal", bb_vs_steal)
    if faced_flop_cbet_after_bb_defend is not None:
        c.add("BB-defend: fold to flop c-bet", faced_flop_cbet_after_bb_defend)
    if flop_cbet is not None:
        c.add("Flop c-bet", flop_cbet)
    if turn_barrel is not None:
        c.add("Turn barrel after flop c-bet", turn_barrel)
    if river_call is not None:
        c.add("River call vs bet", river_call)

    result = (hh.finishing_stacks[player] - hh.starting_stacks[player]) / bb
    net["all"] += result
    net[f"pos {pos}"] += result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--no-replay", action="store_true", help="skip the replay check (faster)")
    args = parser.parse_args()

    truth = json.loads((args.folder / "ground_truth.json").read_text(encoding="utf-8"))
    hero = truth["hero"]

    tags = {o["name"] for pool in truth["opponents"].values() for o in pool if o["archetype"] == "TAG"}
    hero_c, pool_c, tag_c = Counter2(), Counter2(), Counter2()
    tag_net: dict[str, float] = defaultdict(float)
    hero_net: dict[str, float] = defaultdict(float)
    pool_net: dict[str, float] = defaultdict(float)
    hero_pos_hands: dict[str, int] = defaultdict(int)
    hands = mismatches = 0

    for path in sorted((args.folder / "sessions").glob("*.phhs")):
        with open(path, "rb") as fp:
            for hh in HandHistory.load_all(fp):
                hands += 1
                if not args.no_replay:
                    *_, final = iter(hh)
                    if list(final.stacks) != list(hh.finishing_stacks):
                        mismatches += 1
                for k, name in enumerate(hh.players):
                    if name == hero:
                        analyse_hand(hh, k, hero_c, hero_net)
                        hero_pos_hands[POSITIONS[k]] += 1
                    else:
                        analyse_hand(hh, k, pool_c, pool_net)
                        if name in tags:
                            analyse_hand(hh, k, tag_c, tag_net)

    print(f"{hands} hands checked" + ("" if args.no_replay else f", {mismatches} replay mismatches"))
    print(f"\n{'Stat':32} {'Hero':>22} {'Opponent pool':>22} {'TAG regulars':>22}")
    for key in sorted(hero_c.opp, key=lambda k: (k.startswith("VPIP "), k)):
        print(f"{key:32} {hero_c.pct(key):>22} {pool_c.pct(key):>22} {tag_c.pct(key):>22}")
    print(f"\nHero result: {100 * hero_net['all'] / max(1, hands):+.1f} bb/100")
    for pos in POSITIONS:
        n = hero_pos_hands[pos]
        if n:
            print(f"  {pos:4} {100 * hero_net[f'pos {pos}'] / n:+7.1f} bb/100 (n={n})")
    r = truth["results"]
    print(f"\nTilt hands: {r['tilt_hands']} at {r['tilt_bb_per_100']} bb/100; "
          f"late-night: {r['late_night_hands']} hands at {r['late_night_bb_per_100']} bb/100")


if __name__ == "__main__":
    main()
