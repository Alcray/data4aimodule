"""
HIDDEN server-side evaluation suite for the Data for AI Connect-4 exam.
This file stays strictly on the instructor's machine and is NEVER included in student_kit.zip.
"""

from __future__ import annotations

from typing import Any

import numpy as np


import connect4 as c4


def evaluate_hidden(policy: Any) -> dict[str, Any]:
    """
    Hidden multi-tier Connect-4 evaluation suite.
    Win = 1.0, Draw = 0.5, Loss = 0.0.
    """
    rng = np.random.default_rng(20261219)
    specs = [
        ("tier1", lambda s: c4.RandomBot(seed=s), 16, 1.0),
        ("tier2", lambda s: c4.TacticalBot(noise=0.18, seed=s), 20, 1.5),
        ("tier3", lambda s: c4.MinimaxBot(depth=2, noise=0.10, seed=s), 20, 2.0),
        ("tier4", lambda s: c4.MinimaxBot(depth=3, noise=0.06, seed=s), 24, 2.5),
        ("tier5", lambda s: c4.MinimaxBot(depth=4, noise=0.08, seed=s), 16, 3.0),
    ]

    weighted_sum = 0.0
    weight_total = 0.0
    wins = 0
    draws = 0
    losses = 0

    for idx, (_tier, mk_opp, n_games, weight) in enumerate(specs):
        pts = 0.0
        for g in range(n_games):
            opp = mk_opp(50000 * (idx + 1) + g)
            if g < 2:
                opening: list[int] = []
            elif g < n_games // 2:
                opening = [int(rng.integers(0, c4.COLS))]
            else:
                opening = [int(rng.integers(0, c4.COLS)), int(rng.integers(0, c4.COLS))]

            if g % 2 == 0:
                res, _ = c4.play_game(policy, opp, opening_moves=opening)
            else:
                res, _ = c4.play_game(opp, policy, opening_moves=opening)
                res = -res

            if res == 1:
                pts += 1.0
                wins += 1
            elif res == 0:
                pts += 0.5
                draws += 1
            else:
                losses += 1

        rate = pts / n_games
        weighted_sum += weight * rate
        weight_total += weight

    return {
        "score": weighted_sum / weight_total,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "total_games": wins + draws + losses,
    }
