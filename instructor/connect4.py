"""
Fast, minimal Connect-4 engine and built-in bots for the Data for AI exam.

Board convention (canonical perspective):
- Shape: (6, 7), dtype=int8
- Row 0 is the TOP row, row 5 is the BOTTOM row.
- Values in canonical form:
    +1 = current player's pieces (the player about to move)
    -1 = opponent's pieces
     0 = empty cell
"""

from __future__ import annotations

import numpy as np

ROWS = 6
COLS = 7

# Precompute all 69 four-in-a-row winning line coordinate tuples
_LINES: list[tuple[tuple[int, int], ...]] = []
for _r in range(ROWS):
    for _c in range(COLS - 3):
        _LINES.append(((_r, _c), (_r, _c + 1), (_r, _c + 2), (_r, _c + 3)))
for _r in range(ROWS - 3):
    for _c in range(COLS):
        _LINES.append(((_r, _c), (_r + 1, _c), (_r + 2, _c), (_r + 3, _c)))
for _r in range(ROWS - 3):
    for _c in range(COLS - 3):
        _LINES.append(((_r, _c), (_r + 1, _c + 1), (_r + 2, _c + 2), (_r + 3, _c + 3)))
for _r in range(3, ROWS):
    for _c in range(COLS - 3):
        _LINES.append(((_r, _c), (_r - 1, _c + 1), (_r - 2, _c + 2), (_r - 3, _c + 3)))

LINE_ROWS = np.array([[p[0] for p in line] for line in _LINES], dtype=np.intp)
LINE_COLS = np.array([[p[1] for p in line] for line in _LINES], dtype=np.intp)

# Center-first column ordering improves alpha-beta pruning and tie-breaking
CENTER_ORDER = (3, 2, 4, 1, 5, 0, 6)

# ---------------------------------------------------------------------------
# Fast bitboard internals (7 columns x 7 bits/col; bit 0 = bottom of col 0)
# ---------------------------------------------------------------------------
_H1 = 7  # 6 rows + 1 sentinel bit per column
_BOTTOM_MASK = [1 << (c * _H1) for c in range(COLS)]
_TOP_MASK = [1 << (c * _H1 + (ROWS - 1)) for c in range(COLS)]
_COL_MASK = [((1 << ROWS) - 1) << (c * _H1) for c in range(COLS)]
_FULL_MASK = sum(_COL_MASK)

# Bit masks for all 69 winning lines (for blazing fast heuristic evaluation)
_LINE_MASKS: list[int] = []
for _line in _LINES:
    _m = 0
    for _r, _c in _line:
        _bit_row = (ROWS - 1) - _r
        _m |= 1 << (_c * _H1 + _bit_row)
    _LINE_MASKS.append(_m)

_CENTER_MASK = _COL_MASK[3]
_NEAR_CENTER_MASK = _COL_MASK[2] | _COL_MASK[4]


def _bb_has_won(bb: int) -> bool:
    # Horizontal (stride 7), vertical (stride 1), diag1 (stride 6), diag2 (stride 8)
    m = bb & (bb >> 7)
    if m & (m >> 14):
        return True
    m = bb & (bb >> 1)
    if m & (m >> 2):
        return True
    m = bb & (bb >> 6)
    if m & (m >> 12):
        return True
    m = bb & (bb >> 8)
    if m & (m >> 16):
        return True
    return False


def _board_to_bb(board: np.ndarray) -> tuple[int, int]:
    """Convert canonical (6, 7) numpy board to (me_bb, mask_bb)."""
    me = 0
    mask = 0
    for c in range(COLS):
        col_base = c * _H1
        for r in range(ROWS):
            v = int(board[r, c])
            if v != 0:
                bit = 1 << (col_base + (ROWS - 1 - r))
                mask |= bit
                if v == 1:
                    me |= bit
    return me, mask


def _bb_heuristic(me: int, mask: int) -> float:
    opp = mask ^ me
    score = 3.0 * ((me & _CENTER_MASK).bit_count() - (opp & _CENTER_MASK).bit_count())
    score += 1.0 * ((me & _NEAR_CENTER_MASK).bit_count() - (opp & _NEAR_CENTER_MASK).bit_count())
    for lm in _LINE_MASKS:
        m_bits = me & lm
        o_bits = opp & lm
        if m_bits and o_bits:
            continue
        if m_bits:
            cnt = m_bits.bit_count()
            if cnt == 3:
                score += 12.0
            elif cnt == 2:
                score += 3.0
        elif o_bits:
            cnt = o_bits.bit_count()
            if cnt == 3:
                score -= 14.0
            elif cnt == 2:
                score -= 3.5
    return score


def _bb_negamax(me: int, mask: int, depth: int, alpha: float, beta: float) -> float:
    if mask == _FULL_MASK:
        return 0.0
    # Immediate winning move check
    for c in CENTER_ORDER:
        if not (mask & _TOP_MASK[c]):
            nxt_mask = mask | (mask + _BOTTOM_MASK[c])
            move_bit = nxt_mask ^ mask
            if _bb_has_won(me | move_bit):
                return 10000.0 + depth
    if depth == 0:
        return _bb_heuristic(me, mask)

    opp = mask ^ me
    best = -1e9
    for c in CENTER_ORDER:
        if not (mask & _TOP_MASK[c]):
            nxt_mask = mask | (mask + _BOTTOM_MASK[c])
            val = -_bb_negamax(opp, nxt_mask, depth - 1, -beta, -alpha)
            if val > best:
                best = val
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
    return best


# ---------------------------------------------------------------------------
# Public NumPy Board API
# ---------------------------------------------------------------------------


def empty_board() -> np.ndarray:
    return np.zeros((ROWS, COLS), dtype=np.int8)


def legal_moves(board: np.ndarray) -> list[int]:
    return [c for c in range(COLS) if board[0, c] == 0]


def legal_mask(board: np.ndarray) -> np.ndarray:
    return board[0] == 0


def drop_piece(board: np.ndarray, col: int, player: int = 1) -> np.ndarray:
    if col < 0 or col >= COLS or board[0, col] != 0:
        raise ValueError(f"Illegal move: column {col}")
    nxt = board.copy()
    for r in range(ROWS - 1, -1, -1):
        if nxt[r, col] == 0:
            nxt[r, col] = player
            return nxt
    raise ValueError(f"Column {col} is full")


def has_won(board: np.ndarray, player: int) -> bool:
    me, mask = _board_to_bb(board)
    return _bb_has_won(me if player == 1 else (mask ^ me))


def step_canonical(board: np.ndarray, col: int) -> tuple[np.ndarray, int, bool]:
    after = drop_piece(board, col, player=1)
    if has_won(after, 1):
        return (-after).astype(np.int8), 1, True
    if not np.any(after[0] == 0):
        return (-after).astype(np.int8), 0, True
    return (-after).astype(np.int8), 0, False


def is_valid_board_and_move(board: np.ndarray, action: int) -> bool:
    if board.shape != (ROWS, COLS):
        return False
    if not np.all((board == -1) | (board == 0) | (board == 1)):
        return False
    for c in range(COLS):
        seen_piece = False
        for r in range(ROWS):
            if board[r, c] != 0:
                seen_piece = True
            elif seen_piece:
                return False
    n_me = int(np.sum(board == 1))
    n_opp = int(np.sum(board == -1))
    if not (n_me == n_opp or n_opp == n_me + 1):
        return False
    if not (0 <= int(action) < COLS):
        return False
    if board[0, int(action)] != 0:
        return False
    me, mask = _board_to_bb(board)
    if _bb_has_won(me) or _bb_has_won(mask ^ me):
        return False
    return True


def render_board(board: np.ndarray, perspective_player: int = 1, last_col: int | None = None) -> str:
    b = board if perspective_player == 1 else -board
    sym = {0: ".", 1: "X", -1: "O"}
    lines = []
    if last_col is not None:
        lines.append(" " * (2 + last_col * 2) + "v")
    lines.append("  0 1 2 3 4 5 6")
    lines.append(" +-------------+")
    for r in range(ROWS):
        row_str = " ".join(sym[int(b[r, c])] for c in range(COLS))
        lines.append(f" |{row_str}|")
    lines.append(" +-------------+")
    return "\n".join(lines)


def evaluate_board_heuristic(board: np.ndarray) -> float:
    me, mask = _board_to_bb(board)
    if _bb_has_won(me):
        return 10000.0
    if _bb_has_won(mask ^ me):
        return -10000.0
    return _bb_heuristic(me, mask)


# ---------------------------------------------------------------------------
# Built-in Policies / Bots (all take canonical board -> column int)
# ---------------------------------------------------------------------------


class RandomBot:
    name = "RandomBot"

    def __init__(self, seed: int = 0):
        self.rng = np.random.default_rng(seed)

    def act(self, board: np.ndarray) -> int:
        moves = legal_moves(board)
        return int(self.rng.choice(moves))


class TacticalBot:
    """Wins in 1, blocks opponent win in 1, avoids immediate blunder, otherwise 1-ply heuristic."""

    def __init__(self, noise: float = 0.15, seed: int = 0):
        self.noise = noise
        self.rng = np.random.default_rng(seed)
        self.name = f"Tactical(n={noise:.2f})"

    def act(self, board: np.ndarray) -> int:
        me, mask = _board_to_bb(board)
        opp = mask ^ me
        moves = [c for c in CENTER_ORDER if not (mask & _TOP_MASK[c])]
        if self.noise > 0 and self.rng.random() < self.noise:
            return int(self.rng.choice(moves))

        for c in moves:
            nxt_mask = mask | (mask + _BOTTOM_MASK[c])
            if _bb_has_won(me | (nxt_mask ^ mask)):
                return c
        for c in moves:
            nxt_mask = mask | (mask + _BOTTOM_MASK[c])
            if _bb_has_won(opp | (nxt_mask ^ mask)):
                return c

        safe = []
        for c in moves:
            nxt_mask = mask | (mask + _BOTTOM_MASK[c])
            opp_wins = False
            for oc in CENTER_ORDER:
                if not (nxt_mask & _TOP_MASK[oc]):
                    nxt2 = nxt_mask | (nxt_mask + _BOTTOM_MASK[oc])
                    if _bb_has_won(opp | (nxt2 ^ nxt_mask)):
                        opp_wins = True
                        break
            if not opp_wins:
                safe.append(c)
        pool = safe if safe else moves
        best_c = pool[0]
        best_s = -1e9
        for c in pool:
            nxt_mask = mask | (mask + _BOTTOM_MASK[c])
            s = _bb_heuristic(me | (nxt_mask ^ mask), nxt_mask)
            if s > best_s:
                best_s = s
                best_c = c
        return best_c


class MinimaxBot:
    """Fast bitboard alpha-beta minimax bot with deterministic center-first tie-breaking."""

    def __init__(self, depth: int = 3, noise: float = 0.0, seed: int = 0):
        self.depth = depth
        self.noise = noise
        self.rng = np.random.default_rng(seed)
        self.name = f"Minimax(d={depth},n={noise:.2f})" if noise > 0 else f"Minimax(d={depth})"

    def act(self, board: np.ndarray) -> int:
        me, mask = _board_to_bb(board)
        opp = mask ^ me
        moves = [c for c in CENTER_ORDER if not (mask & _TOP_MASK[c])]
        if len(moves) == 1:
            return moves[0]
        if self.noise > 0 and self.rng.random() < self.noise:
            return int(self.rng.choice(moves))

        for c in moves:
            nxt_mask = mask | (mask + _BOTTOM_MASK[c])
            if _bb_has_won(me | (nxt_mask ^ mask)):
                return c

        best_move = moves[0]
        best_val = -1e9
        alpha = -1e9
        beta = 1e9
        for c in moves:
            nxt_mask = mask | (mask + _BOTTOM_MASK[c])
            val = -_bb_negamax(opp, nxt_mask, self.depth - 1, -beta, -alpha)
            if val > best_val:
                best_val = val
                best_move = c
            if val > alpha:
                alpha = val
        return best_move


def play_game(
    policy_p1,
    policy_p2,
    opening_moves: list[int] | None = None,
    record_history: bool = False,
) -> tuple[int, list[tuple[np.ndarray, int, int]]]:
    """
    Play one full Connect-4 game.
    Returns:
      result: +1 if policy_p1 wins, -1 if policy_p2 wins, 0 for draw.
      history: list of (canonical_board, action, player_id (+1 or -1)).
    """
    board = empty_board()
    turn = 1
    history: list[tuple[np.ndarray, int, int]] = []

    if opening_moves:
        for col in opening_moves:
            if board[0, col] != 0:
                continue
            board, outcome, done = step_canonical(board, col)
            if done:
                return (turn if outcome == 1 else 0), history
            turn = -turn

    for _ in range(ROWS * COLS):
        pol = policy_p1 if turn == 1 else policy_p2
        action = int(pol.act(board))
        if board[0, action] != 0:
            return -turn, history
        if record_history:
            history.append((board.copy(), action, turn))
        board, outcome, done = step_canonical(board, action)
        if done:
            return (turn if outcome == 1 else 0), history
        turn = -turn

    return 0, history
