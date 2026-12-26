import warnings
from datetime import datetime

from pokerkit import Card, HandHistory

from synth.cards import postflop_strength, preflop_percentiles
from synth.generate import HERO_NAME, censor, generate

warnings.filterwarnings("ignore", module="pokerkit")


def cards(text: str) -> list[Card]:
    return list(Card.parse(text))


def test_preflop_ranking():
    pct = preflop_percentiles()
    assert len(pct) == 169
    assert min(pct, key=pct.get) == "AA"
    assert max(pct.values()) == 1.0
    assert pct["AKs"] < pct["T9s"] < pct["72o"]


def test_postflop_strength_order():
    board = cards("Kd7s2c")
    set_ = postflop_strength(cards("7h7c"), board)[0]
    top_pair = postflop_strength(cards("KhQc"), board)[0]
    air = postflop_strength(cards("9h8c"), board)[0]
    assert set_ > top_pair > air


def test_censor_hides_only_opponents():
    actions = ["d dh p1 AhKd", "d dh p2 7c7d", "p2 cbr 30", "p1 cc", "p2 sm 7c7d"]
    out = censor(actions, hero_idx=0)
    assert out[0] == "d dh p1 AhKd"
    assert out[1] == "d dh p2 ????"
    assert out[-1] == "p2 sm 7c7d"   # shown at showdown, still visible


def _load(folder):
    hands = []
    for path in sorted((folder / "sessions").glob("*.phhs")):
        with open(path, "rb") as fp:
            hands.extend(HandHistory.load_all(fp))
    return hands


def test_generated_files_are_valid(tmp_path):
    generate(150, seed=1, out=tmp_path, start=datetime(2025, 1, 1), months=1)
    assert (tmp_path / "ground_truth.json").exists()
    hands = _load(tmp_path)
    assert len(hands) == 150
    assert len({hh.hand for hh in hands}) == 150

    for hh in hands:
        hero = hh.players.index(HERO_NAME)
        *_, final = iter(hh)
        assert list(final.stacks) == list(hh.finishing_stacks)
        assert sum(hh.finishing_stacks) == sum(hh.starting_stacks)   # no rake
        for action in hh.actions:
            if action.startswith("d dh"):
                visible = "?" not in action
                assert visible == action.startswith(f"d dh p{hero + 1} ")


def test_same_seed_same_output(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for folder in (a, b):
        generate(80, seed=3, out=folder, start=datetime(2025, 1, 1), months=1)
    assert [hh.actions for hh in _load(a)] == [hh.actions for hh in _load(b)]
