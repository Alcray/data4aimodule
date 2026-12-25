#!/usr/bin/env python3
"""
INSTRUCTOR REFERENCE POLICY (Boss on the leaderboard!).
Keep this file private during the exam; show it during the final debrief!

Demonstrates core Data-for-AI principles:
  1. Strong, deterministic teacher (Minimax depth=4, consistent tie-breaking)
  2. Exact board deduplication (no wasted budget on repeated opening moves)
  3. Symmetry augmentation (left-right board reflection)
  4. Multi-round DAgger (on-policy state collection from current learned policy
     against diverse opponents -> fixes covariate shift!)
  5. Tactical critical-state prioritization (win-in-1 / block-in-1 / sharp forks)
"""

from __future__ import annotations

import os
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

import connect4 as c4
import evaluator as ev
import model as m


def is_tactical_state(board: np.ndarray) -> bool:
    """True if current player can win in 1 or must block opponent's win in 1."""
    for c in c4.legal_moves(board):
        if c4.has_won(c4.drop_piece(board, c, 1), 1):
            return True
        if c4.has_won(c4.drop_piece(board, c, -1), -1):
            return True
    return False


def add_labeled_states(
    states: list[np.ndarray],
    teacher: c4.MinimaxBot,
    boards_out: list[np.ndarray],
    actions_out: list[int],
    seen: set[bytes],
    max_total: int,
    tactical_only: bool = False,
) -> int:
    added = 0
    for b in states:
        if len(boards_out) >= max_total:
            break
        if tactical_only and not is_tactical_state(b):
            continue
        key = b.tobytes()
        if key in seen:
            continue
        a = teacher.act(b)
        seen.add(key)
        boards_out.append(b)
        actions_out.append(a)
        added += 1

        # Symmetry augmentation (horizontal reflection)
        if len(boards_out) < max_total:
            b_flip = b[:, ::-1].copy()
            key_flip = b_flip.tobytes()
            if key_flip not in seen:
                seen.add(key_flip)
                boards_out.append(b_flip)
                actions_out.append((c4.COLS - 1) - a)
                added += 1
    return added


def collect_states_from_matchups(
    p1_factory,
    p2_factory,
    n_games: int,
    seed: int = 0,
) -> list[np.ndarray]:
    rng = np.random.default_rng(seed)
    out: list[np.ndarray] = []
    for g in range(n_games):
        opening = (
            [int(rng.integers(0, c4.COLS)), int(rng.integers(0, c4.COLS))]
            if g % 3 != 0
            else [int(rng.integers(0, c4.COLS))]
        )
        p1 = p1_factory(g)
        p2 = p2_factory(g)
        if g % 2 == 0:
            _, hist = c4.play_game(p1, p2, opening_moves=opening, record_history=True)
        else:
            _, hist = c4.play_game(p2, p1, opening_moves=opening, record_history=True)
        for b, _, _ in hist:
            out.append(b)
    return out


def build_instructor_dataset(budget: int = m.MAX_EXAMPLES) -> tuple[np.ndarray, np.ndarray]:
    t0 = time.perf_counter()
    teacher = c4.MinimaxBot(depth=4, noise=0.0)
    boards: list[np.ndarray] = []
    actions: list[int] = []
    seen: set[bytes] = set()

    # Stage 1: Diverse seed pool (1400 unique + flipped states from mixed opponents)
    print("[Stage 1] Collecting diverse initial trajectories...")
    s1 = collect_states_from_matchups(
        lambda g: c4.TacticalBot(noise=0.25, seed=g),
        lambda g: c4.MinimaxBot(depth=2, noise=0.20, seed=5000 + g),
        n_games=120,
        seed=1,
    )
    add_labeled_states(s1, teacher, boards, actions, seen, max_total=min(1400, budget))
    print(f"  -> {len(boards)} rows ({time.perf_counter() - t0:.1f}s)")

    # Stage 2: DAgger Round 1 (train policy on Stage 1, roll out against Tactical & Minimax-2/3)
    print("[Stage 2] DAgger Round 1 (on-policy error coverage)...")
    pol1, _ = m.train_policy(np.array(boards, dtype=np.int8), np.array(actions, dtype=np.int8))
    s2 = collect_states_from_matchups(
        lambda g: pol1,
        lambda g: c4.MinimaxBot(depth=3 if g % 2 == 0 else 2, noise=0.12, seed=10000 + g),
        n_games=140,
        seed=2,
    )
    # Prioritize tactical states first, then general on-policy states
    add_labeled_states(s2, teacher, boards, actions, seen, max_total=min(2000, budget), tactical_only=True)
    add_labeled_states(s2, teacher, boards, actions, seen, max_total=min(2700, budget), tactical_only=False)
    print(f"  -> {len(boards)} rows ({time.perf_counter() - t0:.1f}s)")

    # Stage 3: DAgger Round 2 (roll out stronger policy against strong Minimax-3/4 + Tactical)
    print("[Stage 3] DAgger Round 2 (hard tactical & deep opponent states)...")
    pol2, _ = m.train_policy(np.array(boards, dtype=np.int8), np.array(actions, dtype=np.int8))
    s3 = collect_states_from_matchups(
        lambda g: pol2,
        lambda g: c4.MinimaxBot(depth=4 if g % 3 == 0 else 3, noise=0.08, seed=20000 + g),
        n_games=160,
        seed=3,
    )
    add_labeled_states(s3, teacher, boards, actions, seen, max_total=min(3400, budget), tactical_only=True)
    add_labeled_states(s3, teacher, boards, actions, seen, max_total=budget, tactical_only=False)
    print(f"  -> {len(boards)} rows total in {time.perf_counter() - t0:.1f}s")

    return np.array(boards, dtype=np.int8), np.array(actions, dtype=np.int8)


def main() -> None:
    out_dir = os.path.join(ROOT, "instructor", "data")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "instructor_data.npz")

    boards, actions = build_instructor_dataset(budget=m.MAX_EXAMPLES)
    np.savez_compressed(out_path, boards=boards, actions=actions)
    print(f"Saved instructor dataset to {out_path}")

    policy, sec = m.train_policy(boards, actions, name="Instructor Policy")
    res = ev.evaluate_hidden(policy)
    print(f"\nInstructor Policy (train={sec:.2f}s):")
    print(f"  HIDDEN score: {res['score']*100:.1f}% (W={res['wins']} D={res['draws']} L={res['losses']})")


if __name__ == "__main__":
    main()
