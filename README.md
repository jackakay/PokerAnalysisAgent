# PokerAnalysisAgent

A web app where poker players explore their hand history and ask an AI questions
about their game. Personal tool and portfolio project.

**Status:** the synthetic data generator is done. The website (`web/`) has a basic
chat page with placeholder replies and empty tabs. The database and agent are
planned, not built.

## Plan

### What it does

- **Chat (core feature):** ask things like "Why do I lose so much from the big
  blind?" The model calls functions that fetch stats and hands, then explains them.
- **Dashboard:** hand history and key stats alongside the chat. Graphs come later.
- **Data:** visitors first see the synthetic career. Uploading your own hands
  (PokerStars first) comes later, along with user accounts.
- **Scope:** 6-max no-limit hold'em cash games first. Tournaments may come later.
- **Reviews only:** hands are analysed after a session. No live advice during play.

### Stack

| Part | Choice | Why |
|---|---|---|
| Frontend | Next.js on Vercel | Interactive chat and dashboard, simple deployment |
| Backend | Python + FastAPI on Vercel | Same language as the parser and generator |
| Database | Postgres (Supabase) | Permanent storage, many users, login and file storage included |
| Parsing | PokerKit | Reads PHH and can convert PokerStars files |
| Model | Gemini Flash, free tier | Free to run; kept behind a small interface so it can be swapped |

Still to check: function calling on the Gemini free tier, and its current request
limits. Free-tier prompts may be used to improve Google's products, so users must
be told before they upload their own hands.

### How a question is answered

```
Browser -> FastAPI -> Gemini: question + list of available functions
                      Gemini -> "call get_stats(position=BB)"
           FastAPI -> Postgres: runs a fixed, safe query
           FastAPI -> Gemini: small JSON result
                      (repeats until Gemini has enough)
Browser <- FastAPI <- Gemini: written answer, streamed into the chat
```

1. Hands are parsed once on loading and saved as one row per player per hand, with
   facts such as "faced a steal" and "defended" already worked out.
2. Gemini chooses which functions to call. It never touches the database.
3. Python functions query Postgres and return a few numbers with sample sizes.
4. Gemini explains the result. The stats it used are shown beneath the answer.

### Design rules

- **SQL does the maths, the model does the reasoning.**
- **One set of stat functions** serves both the dashboard and the chat, so their
  numbers match.
- **Every hand has a `user_id`.** The server fills it in on every query, never the
  model. Postgres row-level security is a second barrier.
- **The synthetic career belongs to a shared, read-only demo user.**
- **Limit chat messages per visitor,** because everyone shares the same model quota.
- **Process large uploads in batches,** because Vercel functions have time limits.

### Planned functions

| Function | Returns |
|---|---|
| `get_career_summary` | Hands, win rate and results by stake |
| `get_stats` | VPIP, PFR, 3-bet, c-bet and similar, filtered and grouped |
| `get_results_over_time` | Win rate trend |
| `find_hands` | Hands matching a pattern, such as big losses in 3-bet pots |
| `get_hand` | One hand, for review |
| `compare_to_baseline` | The player's stats against typical ranges |

### Build order

- [x] Synthetic hand histories with planted leaks
- [ ] Postgres schema and loading script, checked against `synth.validate`
- [ ] Stat functions, with tests
- [ ] Agent with a command-line chat
- [ ] Check how many planted leaks the agent finds, using `ground_truth.json`
- [ ] FastAPI endpoints, then the Next.js chat and dashboard
- [ ] Deploy the demo to Vercel
- [ ] Graphs, accounts and uploads

## Synthetic data generator

Until real hand histories are available, `synth/` generates a realistic, made-up
career in the [PHH format](https://phh.readthedocs.io/) (Poker Hand History, a
TOML-based text format read and written by [PokerKit](https://github.com/uoftcprg/pokerkit)).

- **Game:** 6-max no-limit hold'em cash, NL10 → NL25 → NL50 over 18 months.
- **Hero:** `SynthHero`, auto top-up to 100bb. Every hand is played out by PokerKit, so the rules, pots and side pots are correct.
- **Realistic visibility:** only the hero's hole cards are shown (`d dh p3 AhKd`). Opponents' cards are `????` unless they showed them at showdown. Losing hands are mucked.
- **Opponents:** a pool of made-up screen names per stake, each with an archetype (TAG, LAG, nit, fish, maniac) and their own variation. The pool gets tougher at higher stakes.
- **Planted leaks** the analysis agent should find:

  | Leak | What the hero does |
  |---|---|
  | `bb_overdefend_then_fold` | Defends the BB far too wide against steals, then folds to most flop c-bets |
  | `folds_too_much_to_3bet` | Folds about 75–80% of opens to a 3-bet |
  | `turn_giveup` | C-bets the flop but rarely bets the turn |
  | `river_overcall` | Calls river bets with any pair |
  | `tilt_after_big_loss` | Plays loose and spewy for 40 hands after losing 60bb+ in a hand |
  | `late_night_sessions` | Plays looser in sessions starting 23:00–04:00 |

### Usage

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # on macOS/Linux: .venv/bin/pip

# ~5 minutes for 30,000 hands; same seed gives the same files
.venv/Scripts/python -m synth.generate --hands 30000 --seed 7 --out data/synthetic

# Replays every hand and prints hero stats against the opponent pool
.venv/Scripts/python -m synth.validate data/synthetic

.venv/Scripts/python -m pytest -q
```

### Output

```
data/synthetic/
  sessions/2025-07-04_2013_NL10.phhs   one file per session, many hands each
  ground_truth.json                    the hero's leaks, settings, results and opponent archetypes
```

`ground_truth.json` is the answer key, for testing the agent. Don't give it to the agent.

All chip amounts are in US cents. There is no rake.
PokerKit can also convert real PokerStars hand histories to PHH
(`HandHistory.from_pokerstars`), so the same pipeline can later run on real data.
