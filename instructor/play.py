#!/usr/bin/env python3
"""
Play Connect-4 interactively against a policy trained on YOUR dataset!

Usage:
    python play.py baseline_data.npz          # play in terminal (you go first)
    python play.py baseline_data.npz --second # model goes first
    python play.py --bot minimax3             # play against built-in Minimax(depth=3)
"""

from __future__ import annotations

import argparse
import sys

import connect4 as c4
import model as m


def main() -> None:
    parser = argparse.ArgumentParser(description="Play Connect-4 against your trained model or a built-in bot.")
    parser.add_argument("dataset", nargs="?", help="Path to your .npz dataset")
    parser.add_argument("--bot", choices=["random", "tactical", "minimax3", "minimax4"], help="Play against a built-in bot instead")
    parser.add_argument("--second", action="store_true", help="Let the AI move first")
    args = parser.parse_args()

    if args.bot:
        bots = {
            "random": c4.RandomBot(seed=42),
            "tactical": c4.TacticalBot(noise=0.0, seed=42),
            "minimax3": c4.MinimaxBot(depth=3, noise=0.0),
            "minimax4": c4.MinimaxBot(depth=4, noise=0.0),
        }
        ai = bots[args.bot]
        ai_name = ai.name
    elif args.dataset:
        boards, actions, stats = m.load_dataset(args.dataset)
        print(f"Training model on {args.dataset} ({stats['num_rows']} rows)...")
        ai, sec = m.train_policy(boards, actions, name=args.dataset)
        ai_name = f"Model({args.dataset})"
        print(f"Ready in {sec:.2f}s!\n")
    else:
        print("Provide either a dataset path or --bot <name>.", file=sys.stderr)
        sys.exit(1)

    human_side = -1 if args.second else 1
    board = c4.empty_board()
    turn = 1  # +1 = X (first), -1 = O (second)
    last_col = None

    print(f"You are {'X (first)' if human_side == 1 else 'O (second)'} vs {ai_name}")
    print("Enter column 0..6 (or 'q' to quit).\n")

    while True:
        print(c4.render_board(board, perspective_player=turn, last_col=last_col))
        lm = c4.legal_moves(board)
        if not lm:
            print("\nDraw!")
            break

        if turn == human_side:
            while True:
                raw = input(f"\nYour move {lm}: ").strip().lower()
                if raw in ("q", "quit", "exit"):
                    print("Bye!")
                    return
                if raw.isdigit() and int(raw) in lm:
                    col = int(raw)
                    break
                print(f"Invalid move. Choose from {lm}.")
        else:
            if hasattr(ai, "move_probabilities"):
                probs = ai.move_probabilities(board)
                prob_str = " ".join(f"{c}:{probs[c]*100:4.1f}%" for c in range(c4.COLS))
                print(f"\nAI probs -> {prob_str}")
            col = int(ai.act(board))
            print(f"{ai_name} plays column {col}\n")

        last_col = col
        board, outcome, done = c4.step_canonical(board, col)
        if done:
            print(c4.render_board(board, perspective_player=-turn, last_col=last_col))
            if outcome == 1:
                print("\nYOU WIN!" if turn == human_side else f"\n{ai_name} WINS!")
            else:
                print("\nDRAW!")
            break
        turn = -turn


if __name__ == "__main__":
    main()
