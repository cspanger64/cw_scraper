"""
Reconstructs a crossword grid (which cells are black, which letters go where)
purely from the clue numbers, directions, and answers -- no image needed.

Standard crossword numbering is deterministic: cells are numbered in reading
order, and a cell gets a number iff it starts an across and/or down entry of
length >= 2. Given the ordered (number, answer) lists we search for the
layout consistent with them.

Rules enforced:
  * a word must be followed by a black square or the grid edge (otherwise two
    entries would merge into one run);
  * every white cell belongs to at least one clued entry;
  * normally every white cell is in BOTH an across and a down entry, but NYT
    Midi grids are allowed to bend that: a white cell may be "unchecked" in
    one direction (a one-square run with no clue). Those are allowed only
    within a small budget, tried in increasing order, so the strictest
    (and almost always correct) reading of the clues wins.
"""
from typing import List, Dict, Optional, Tuple

State = Optional[Tuple[str, int]]
END: Tuple[str, int] = ("", -1)  # sentinel: the next cell in this direction must be black/edge


def _real(s: State) -> bool:
    return s is not None and s is not END


def _try_size(rows: int, cols: int, across: List[Dict], down: List[Dict],
              max_singles: int = 0) -> Optional[List[List[Optional[str]]]]:
    grid: List[List[Optional[str]]] = [[None] * cols for _ in range(rows)]
    down_col: List[State] = [None] * cols

    def solve(r: int, c: int, ai: int, di: int, number: int,
              row_across: State, singles_left: int) -> bool:
        if r == rows:
            if any(_real(s) for s in down_col):
                return False
            return ai == len(across) and di == len(down)

        if c == cols:
            if _real(row_across):
                return False
            return solve(r + 1, 0, ai, di, number, None, singles_left)

        a_state, d_state = row_across, down_col[c]
        a_real, d_real = _real(a_state), _real(d_state)

        # ---- black square (only if no word needs this cell) ----
        if not a_real and not d_real:
            down_col[c] = None
            if solve(r, c + 1, ai, di, number, None, singles_left):
                return True
            down_col[c] = d_state

        # ---- white square ----
        if a_state is END or d_state is END:
            return False  # a word just ended here, so this cell must be black

        a_opts = ["cont"] if a_real else ["new", "single"]
        d_opts = ["cont"] if d_real else ["new", "single"]

        for ao in a_opts:
            for do in d_opts:
                if ao == "single" and do == "single":
                    continue  # a white cell must belong to at least one clued entry
                n_singles = (ao == "single") + (do == "single")
                if n_singles > singles_left:
                    continue

                started_a = started_d = False
                la = ld = None

                if ao == "cont":
                    letters, idx = a_state
                    la = letters[idx]
                    next_a: State = (letters, idx + 1) if idx + 1 < len(letters) else END
                elif ao == "new":
                    if ai >= len(across):
                        continue
                    letters = across[ai]["answer"]
                    if c + len(letters) > cols:
                        continue
                    la = letters[0]
                    next_a = (letters, 1) if len(letters) > 1 else END
                    started_a = True
                else:  # single: unchecked one-square across run
                    next_a = END

                if do == "cont":
                    letters, idx = d_state
                    ld = letters[idx]
                    next_d: State = (letters, idx + 1) if idx + 1 < len(letters) else END
                elif do == "new":
                    if di >= len(down):
                        continue
                    letters = down[di]["answer"]
                    if r + len(letters) > rows:
                        continue
                    ld = letters[0]
                    next_d = (letters, 1) if len(letters) > 1 else END
                    started_d = True
                else:  # single: unchecked one-square down run
                    next_d = END

                if la is not None and ld is not None and la != ld:
                    continue
                letter = la if la is not None else ld

                new_ai, new_di, new_number = ai, di, number
                if started_a and started_d:
                    if across[ai]["num"] != number or down[di]["num"] != number:
                        continue
                    new_ai, new_di, new_number = ai + 1, di + 1, number + 1
                elif started_a:
                    if across[ai]["num"] != number:
                        continue
                    new_ai, new_number = ai + 1, number + 1
                elif started_d:
                    if down[di]["num"] != number:
                        continue
                    new_di, new_number = di + 1, number + 1

                grid[r][c] = letter
                down_col[c] = next_d
                if solve(r, c + 1, new_ai, new_di, new_number, next_a, singles_left - n_singles):
                    return True
                grid[r][c] = None
                down_col[c] = d_state

        return False

    if solve(0, 0, 0, 0, 1, None, max_singles):
        return grid
    return None


def build_grid(across: List[Dict], down: List[Dict], max_dim: int = 9,
               max_singles: int = 4) -> Tuple[int, int, List[List[Optional[str]]]]:
    """
    across, down: lists of {"num": int, "answer": str} (letters only).
    Returns (rows, cols, grid); grid[r][c] is an uppercase letter or None.

    Search order: strict (every cell checked both ways) across all candidate
    sizes first; only if that finds nothing do we allow 1, then 2, ... up to
    `max_singles` unchecked cells.
    """
    across = sorted(across, key=lambda x: x["num"])
    down = sorted(down, key=lambda x: x["num"])

    min_cols = max((len(e["answer"]) for e in across), default=1)
    min_rows = max((len(e["answer"]) for e in down), default=1)

    candidates = sorted(
        ((r, c) for r in range(min_rows, max_dim + 1) for c in range(min_cols, max_dim + 1)),
        key=lambda rc: (rc[0] * rc[1], abs(rc[0] - rc[1])),
    )

    for budget in range(0, max_singles + 1):
        for rows, cols in candidates:
            result = _try_size(rows, cols, across, down, max_singles=budget)
            if result:
                return rows, cols, result

    raise ValueError(
        f"Could not reconstruct a grid (rows>={min_rows}, cols>={min_cols}, "
        f"max_dim={max_dim}, up to {max_singles} unchecked cells) from "
        f"{len(across)} across / {len(down)} down clues"
    )
