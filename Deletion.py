"""Shrink Ray: a daily word game.

Remove one letter at a time. Every step must be a real word.
Keep going until you reach the target length.

Run with:  streamlit run app.py
"""

import json
import random
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

# ---------------- Settings you can change ----------------
START_DATE = date(2026, 12, 17)      # Puzzle #1
TIMEZONE = "America/New_York"        # When the new puzzle unlocks (midnight here)
END_LENGTH = 2                       # 1 = shrink to A or I, 2 = stop at any 2-letter word
MIN_START, MAX_START = 6, 9          # Length range of daily starting words
SHUFFLE_SEED = 5000              # Change to get a different puzzle order
FIRST_WORD = "Startling"            # Puzzle #1 no matter the seed; set to None to let the seed pick
BONUS_SKIP_AHEAD = 100       # Bonus words never come from the next this-many daily puzzles
# ---------------------------------------------------------

WORDS = frozenset(json.loads((Path(__file__).parent / "words.json").read_text()))


def children(word):
    """All real words made by removing exactly one letter."""
    out = []
    for i in range(len(word)):
        c = word[:i] + word[i + 1:]
        if c in WORDS and c not in out:
            out.append(c)
    return out


@lru_cache(maxsize=None)
def solve(word):
    """One path from word down to END_LENGTH, or None if it's a dead end."""
    if len(word) == END_LENGTH:
        return (word,) if word in WORDS else None
    for c in children(word):
        path = solve(c)
        if path:
            return (word,) + path
    return None


@st.cache_data
def puzzle_list(seed, first_word, end_length, min_start, max_start):
    # Settings are arguments so Streamlit's cache rebuilds the list when any of them change.
    # puzzles.json holds the hand-picked pool of daily words (common words only).
    # If it's missing, fall back to every solvable word in the length range.
    file = Path(__file__).parent / "puzzles.json"
    if file.exists():
        pool = json.loads(file.read_text())
    else:
        pool = [w for w in WORDS if min_start <= len(w) <= max_start]
    starts = sorted({w for w in pool if solve(w)})
    random.Random(seed).shuffle(starts)
    if first_word and first_word in starts:
        starts.remove(first_word)
        starts.insert(0, first_word)
    return starts


def today():
    return datetime.now(ZoneInfo(TIMEZONE)).date()


def removed_letter(longer, shorter):
    for i in range(len(longer)):
        if longer[:i] + longer[i + 1:] == shorter:
            return i
    return None


# ---------------- Page ----------------
st.set_page_config(page_title="Deletion", page_icon="D", layout="centered")
st.title("Deletion")

day = today()
puzzles = puzzle_list(SHUFFLE_SEED, FIRST_WORD, END_LENGTH, MIN_START, MAX_START)
today_number = (day - START_DATE).days + 1

if today_number < 1:
    st.info(f"The first puzzle unlocks on {START_DATE:%B %d, %Y}. See you then!")
    st.stop()

# Progress for every puzzle played this session, keyed by puzzle number
games = st.session_state.setdefault("games", {})


def word_for(n):
    return puzzles[(n - 1) % len(puzzles)]


def game_for(key, word):
    if key not in games:
        games[key] = dict(path=[word], mistakes=0,
                          gave_up=False, celebrated=False, message=None)
    return games[key]


def pick_bonus_word():
    """A random word that isn't today's puzzle or one of the next BONUS_SKIP_AHEAD daily puzzles."""
    upcoming = {word_for(n) for n in range(today_number, today_number + BONUS_SKIP_AHEAD + 1)}
    played = {g["path"][0] for k, g in games.items() if str(k).startswith("bonus:")}
    choices = [w for w in puzzles if w not in upcoming and w not in played]
    if not choices:  # every eligible word already played as a bonus this visit
        choices = [w for w in puzzles if w not in upcoming]
    return random.choice(choices)


def status_icon(n):
    g = games.get(n)
    if not g:
        return "⬜"
    if len(g["path"][-1]) == END_LENGTH:
        return "✅"
    if g["gave_up"]:
        return "🏳️"
    return "▶️" if len(g["path"]) > 1 else "⬜"


def label(n):
    d = START_DATE + timedelta(days=n - 1)
    tag = "Today" if n == today_number else f"{d:%a %b %d, %Y}"
    return f"{status_icon(n)} #{n} | {tag}"


# ---------- Archive picker (sidebar) ----------
numbers = list(range(today_number, 0, -1))  # newest first; future puzzles stay locked
try:
    linked = int(st.query_params.get("puzzle", today_number))
except ValueError:
    linked = today_number
if linked not in numbers:
    linked = today_number
if "selected" not in st.session_state:
    st.session_state.selected = linked


number = st.session_state.selected
st.query_params["puzzle"] = str(number)
bonus_word = st.session_state.get("bonus_word")
puzzle_date = START_DATE + timedelta(days=number - 1)

if bonus_word:
    game_key = f"bonus:{bonus_word}"
    start_word = bonus_word
    st.caption("A bonus, random word to play.")
else:
    game_key = number
    start_word = word_for(number)
    when = "Today's puzzle" if number == today_number else "From the archive"
    st.caption(f"Puzzle #{number}: {puzzle_date:%A, %B %d, %Y}")
game = game_for(game_key, start_word)

target = "A or I" if END_LENGTH == 1 else f"any {END_LENGTH}-letter word"
st.write(
    f"Remove one letter at a time from the starting word to reach any 2-letter word. Every step along the way must be a real word."
)

path = game["path"]
current = path[-1]
finished = len(current) == END_LENGTH
over = finished or game["gave_up"]

# Show the chain so far
st.markdown(
    "<div style='font-size:1.4rem;line-height:2.2rem;'>"
    + "<br>".join(
        ("-> " if i else "") + f"<b>{w.upper()}</b>"
        for i, w in enumerate(path)
    )
    + "</div>",
    unsafe_allow_html=True,
)

if game["message"]:
    kind, text = game["message"]
    getattr(st, kind)(text)
    game["message"] = None


def submit(n):
    g = games[n]
    key = f"guess_{n}"
    guess = st.session_state[key].strip().lower()
    st.session_state[key] = ""
    cur = g["path"][-1]
    if not guess:
        return
    if len(guess) != len(cur) - 1 or removed_letter(cur, guess) is None:
        g["message"] = ("warning", f"{guess.upper()} isn't {cur.upper()} with 1 letter removed.")
        g["mistakes"] += 1
    elif guess not in WORDS:
        g["message"] = ("warning", f"{guess.upper()} isn't in the word list.")
        g["mistakes"] += 1
    elif not solve(guess):
        g["message"] = ("warning", f"{guess.upper()} is a word, but it can't be successfully broken into a final 2-letter word. Please try another letter.")
        g["mistakes"] += 1
    else:
        g["path"].append(guess)


if not over:
    st.text_input(
        f"Next word ({len(current) - 1} letters)",
        key=f"guess_{game_key}", on_change=submit, args=(game_key,),
        placeholder="Type and press Enter",
    )
    col2, col3 = st.columns(2)
    if col2.button("Undo", use_container_width=True, disabled=len(path) == 1):
        path.pop()
        st.rerun()
    if col3.button("Give up", use_container_width=True):
        game["gave_up"] = True
        st.rerun()
    st.caption(f"Mistakes: {game['mistakes']}")

if finished:
    if not game["celebrated"]:
        st.balloons()
        game["celebrated"] = True
    st.success("Great job, Gabby :)")
elif game["gave_up"]:
    solution = solve(current)
    st.error("Here's one possible path from the current word:")
    st.markdown(" -> ".join(f"**{w.upper()}**" for w in solution))

if over:
    bonus_label = "Another bonus word" if bonus_word else "Play a bonus word"
    if st.button(bonus_label):
        st.session_state.bonus_word = pick_bonus_word()
        st.rerun()
    if bonus_word:
        if st.button("Back to the daily puzzle"):
            st.session_state.bonus_word = None
            st.rerun()
    # elif number > 1 and status_icon(number - 1) != "✅":
    #     if st.button(f"Try the previous puzzle (#{number - 1})"):
    #         st.session_state.selected = number - 1
    #         st.rerun()

# st.divider()
# with st.expander("How to play"):
#     st.write(
#         "Each day there's a new starting word. Remove one letter at a time (from anywhere in "
#         "the word) so that every step is still a real word. Letters can't be rearranged. "
#         "Proper nouns like people and places are not allowed. "
#     )
