#!/usr/bin/env python3
"""
Starter baseline dataset generator (~2 seconds).

Run this first to verify your setup and make your first leaderboard submission:
    python make_baseline_data.py
    python train_eval.py baseline_data.npz
"""

from __future__ import annotations

import numpy as np

import connect4 as c4


def main() -> None:
    target_rows = 2000
    boards = []
    actions = []

    game_idx = 0
    while len(boards) < target_rows:
        # Very weak baseline: RandomBot vs TacticalBot(noise=0.6)
        p1 = c4.RandomBot(seed=game_idx)
        p2 = c4.TacticalBot(noise=0.60, seed=10000 + game_idx)
        _, history = c4.play_game(p1, p2, record_history=True)
        game_idx += 1

        for board, action, _ in history:
            boards.append(board)
            actions.append(action)
            if len(boards) >= target_rows:
                break

    out_path = "baseline_data.npz"
    np.savez_compressed(
        out_path,
        boards=np.array(boards, dtype=np.int8),
        actions=np.array(actions, dtype=np.int8),
    )
    print(f"Saved {len(boards)} baseline (board, action) pairs to {out_path}")


if __name__ == "__main__":
    main()
