#!/usr/bin/env python3
"""
Local sanity check: validate your .npz dataset, train the fixed model, and run a quick smoke test.
The real benchmark suite runs privately on the leaderboard server.

Usage:
    python train_eval.py my_data.npz
"""

from __future__ import annotations

import argparse
import sys

import numpy as np

import connect4 as c4
import model as m


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate dataset and locally test the fixed Connect-4 model.")
    parser.add_argument("dataset", help="Path to your .npz dataset (keys: boards, actions)")
    args = parser.parse_args()

    try:
        boards, actions, stats = m.load_dataset(args.dataset)
    except Exception as exc:
        print(f"Dataset error: {exc}", file=sys.stderr)
        sys.exit(1)

    print(
        f"Valid dataset! {stats['num_rows']} rows "
        f"({stats['num_unique']} unique, {stats['duplicate_rate'] * 100:.1f}% duplicates)"
    )
    policy, train_sec = m.train_policy(boards, actions, name=args.dataset)
    print(f"Trained fixed model in {train_sec:.2f}s.")

    # Minimal local sanity check vs RandomBot (20 games) — build your own stronger local eval!
    pts = 0.0
    for g in range(20):
        opp = c4.RandomBot(seed=g)
        if g % 2 == 0:
            res, _ = c4.play_game(policy, opp)
        else:
            res, _ = c4.play_game(opp, policy)
            res = -res
        pts += 1.0 if res == 1 else (0.5 if res == 0 else 0.0)

    print(f"Local sanity check vs RandomBot (20 games): {pts / 20 * 100:.1f}%")
    print("Tip: play against your model in 3D with `python play_web.py <dataset.npz>`, or submit to the live leaderboard!")


if __name__ == "__main__":
    main()
