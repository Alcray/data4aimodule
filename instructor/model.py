"""Private instructor-side model. Keep this module off all public routes."""

from __future__ import annotations

import time
from typing import Any

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

import connect4 as c4

MAX_EXAMPLES = 4000
MIN_EXAMPLES = 50


def validate_dataset(boards: np.ndarray, actions: np.ndarray) -> dict[str, Any]:
    """
    Validate submitted (boards, actions) arrays.
    Raises ValueError on invalid format, out-of-budget size, or illegal moves.
    """
    boards = np.asarray(boards, dtype=np.int8)
    actions = np.asarray(actions, dtype=np.int64).reshape(-1)

    if boards.ndim != 3 or boards.shape[1:] != (c4.ROWS, c4.COLS):
        raise ValueError(f"'boards' must have shape (N, 6, 7), got {boards.shape}")
    if len(actions) != len(boards):
        raise ValueError(f"Length mismatch: boards={len(boards)}, actions={len(actions)}")

    n = len(boards)
    if n < MIN_EXAMPLES:
        raise ValueError(f"Dataset too small: {n} < {MIN_EXAMPLES}")
    if n > MAX_EXAMPLES:
        raise ValueError(f"Dataset exceeds budget: {n} > {MAX_EXAMPLES}")

    invalid_count = 0
    seen = set()
    for i in range(n):
        if not c4.is_valid_board_and_move(boards[i], int(actions[i])):
            invalid_count += 1
            if invalid_count <= 3:
                continue
        seen.add(boards[i].tobytes())

    if invalid_count > 0:
        raise ValueError(
            f"Found {invalid_count} invalid (board, action) rows "
            "(must satisfy gravity, turn parity, non-terminal state, and legal column)."
        )

    return {
        "num_rows": n,
        "num_unique": len(seen),
        "duplicate_rate": 1.0 - (len(seen) / max(n, 1)),
    }


def load_dataset(path: str) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    data = np.load(path)
    if "boards" not in data or "actions" not in data:
        raise ValueError("Dataset .npz must contain keys 'boards' and 'actions'.")
    boards = np.asarray(data["boards"], dtype=np.int8)
    actions = np.asarray(data["actions"], dtype=np.int64).reshape(-1)
    stats = validate_dataset(boards, actions)
    return boards, actions, stats


def _line_histograms(arr: np.ndarray) -> np.ndarray:
    """Generic counts of unblocked 4-cell window occupancies across all 69 Connect-4 lines."""
    vals = arr[:, c4.LINE_ROWS, c4.LINE_COLS]  # (M, 69, 4)
    mc = (vals == 1).sum(axis=2)
    oc = (vals == -1).sum(axis=2)
    feats = [
        (mc == 4).sum(axis=1),
        ((mc == 3) & (oc == 0)).sum(axis=1),
        ((mc == 2) & (oc == 0)).sum(axis=1),
        ((mc == 1) & (oc == 0)).sum(axis=1),
        ((oc == 3) & (mc == 0)).sum(axis=1),
        ((oc == 2) & (mc == 0)).sum(axis=1),
        ((oc == 1) & (mc == 0)).sum(axis=1),
    ]
    return np.stack(feats, axis=1).astype(np.float32)


def featurize_move_batch(boards: np.ndarray, cols: np.ndarray) -> np.ndarray:
    """
    Fixed feature representation of candidate move (board, col):
      - afterstate line counts & before->after deltas (14 dims)
      - opponent's potential immediate counter-line count above landing cell (7 dims)
      - column one-hot + normalized landing row (8 dims)
      - local 5x5 patch around landing cell (50 dims)
      - full canonical afterstate board (84 dims)
    """
    m = len(boards)
    afters = boards.copy()
    land_r = np.zeros(m, dtype=np.int32)
    for i in range(m):
        c = int(cols[i])
        for r in range(c4.ROWS - 1, -1, -1):
            if afters[i, r, c] == 0:
                afters[i, r, c] = 1
                land_r[i] = r
                break

    h_before = _line_histograms(boards)
    h_after = _line_histograms(afters)
    h_delta = h_after - h_before

    # Opponent reply directly above landing cell (captures classic Connect-4 vertical setup)
    above = afters.copy()
    has_above = land_r > 0
    for i in range(m):
        if has_above[i]:
            above[i, land_r[i] - 1, int(cols[i])] = -1
    h_above = _line_histograms(above) - h_after

    col_oh = np.eye(c4.COLS, dtype=np.float32)[cols]
    row_f = (land_r.astype(np.float32) / float(c4.ROWS - 1))[:, None]

    padded = np.pad(afters, ((0, 0), (2, 2), (2, 2)), mode="constant", constant_values=2)
    patch_me = np.zeros((m, 25), dtype=np.float32)
    patch_opp = np.zeros((m, 25), dtype=np.float32)
    for i in range(m):
        r0, c0 = int(land_r[i]), int(cols[i])
        p = padded[i, r0 : r0 + 5, c0 : c0 + 5].ravel()
        patch_me[i] = p == 1
        patch_opp[i] = p == -1

    me_raw = (afters == 1).astype(np.float32).reshape(m, -1)
    opp_raw = (afters == -1).astype(np.float32).reshape(m, -1)

    return np.concatenate(
        [h_after, h_delta, h_above, col_oh, row_f, patch_me, patch_opp, me_raw, opp_raw],
        axis=1,
    )


class TrainedConnect4Policy:
    """Policy learned strictly from a submitted (boards, actions) dataset."""

    def __init__(self, clf: HistGradientBoostingClassifier, name: str = "StudentPolicy"):
        self.clf = clf
        self.name = name

    def move_probabilities(self, board: np.ndarray) -> np.ndarray:
        """Return probability/score array of length 7 (illegal moves set to 0)."""
        lm = c4.legal_moves(board)
        probs = np.zeros(c4.COLS, dtype=np.float64)
        if not lm:
            return probs
        bs = np.repeat(board[None, :, :], len(lm), axis=0)
        feats = featurize_move_batch(bs, np.array(lm, dtype=np.int32))
        raw_p = self.clf.predict_proba(feats)[:, 1]
        for col, p in zip(lm, raw_p):
            probs[col] = float(p)
        total = probs.sum()
        if total > 0:
            probs /= total
        return probs

    def act(self, board: np.ndarray) -> int:
        lm = c4.legal_moves(board)
        if len(lm) == 1:
            return lm[0]
        bs = np.repeat(board[None, :, :], len(lm), axis=0)
        feats = featurize_move_batch(bs, np.array(lm, dtype=np.int32))
        scores = self.clf.predict_proba(feats)[:, 1]
        return lm[int(np.argmax(scores))]


def train_policy(
    boards: np.ndarray,
    actions: np.ndarray,
    name: str = "Policy",
) -> tuple[TrainedConnect4Policy, float]:
    """Train the FIXED model on (boards, actions). Returns (policy, train_seconds)."""
    t0 = time.perf_counter()
    b_list: list[np.ndarray] = []
    c_list: list[int] = []
    y_list: list[int] = []

    for b, a in zip(boards, actions):
        a_int = int(a)
        lm = c4.legal_moves(b)
        if a_int not in lm or len(lm) < 2:
            continue
        for c in lm:
            b_list.append(b)
            c_list.append(c)
            y_list.append(1 if c == a_int else 0)

    if len(b_list) < 20:
        raise ValueError("Too few valid training transitions after filtering.")

    X = featurize_move_batch(
        np.array(b_list, dtype=np.int8),
        np.array(c_list, dtype=np.int32),
    )
    y = np.array(y_list, dtype=np.int8)

    clf = HistGradientBoostingClassifier(
        max_iter=120,
        max_depth=7,
        learning_rate=0.08,
        min_samples_leaf=20,
        l2_regularization=1.0,
        random_state=42,
    )
    clf.fit(X, y)
    elapsed = time.perf_counter() - t0
    return TrainedConnect4Policy(clf, name=name), elapsed

