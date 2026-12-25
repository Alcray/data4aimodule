"""Local, read-only exam report. No server endpoint."""

import os
import sqlite3
from pathlib import Path

from dataset import KIT, fingerprint, parse

home = Path(
    os.environ.get(
        "EXAM_HOME", Path.home() / "Library/Application Support/Data4AI-Connect4"
    )
)
db = home / "exam.sqlite3"
if not db.is_file():
    raise SystemExit("Start the exam before opening this report.")
starter = fingerprint(*parse((KIT / "starter.npz").read_bytes())[:2])
with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as con:
    print("Private report · keep off the projector")
    print("Team | Best score | Best job | Successful submissions")
    for name, score, best, attempts in con.execute(
        "SELECT team,score,best_job,attempts FROM teams WHERE score IS NOT NULL ORDER BY score DESC"
    ):
        print(f"{name} | {100 * score:.2f}% | #{best} | {attempts}")
    print("\nPossible matches across teams, excluding the starter sample")
    print(
        "Review the original work before drawing conclusions. Shared generators can produce the same data."
    )
    for row in con.execute(
        """SELECT DISTINCT m.owner,m.other_team,m.first_job,m.second_job
                FROM matching_submissions m JOIN jobs j ON m.first_job=j.job_id WHERE j.digest!=?""",
        (starter,),
    ):
        print(f"{row[0]} (#{row[2]}) and {row[1]} (#{row[3]})")
    print("\nSubmission history and private notes")
    for jid, team, status, score, note, digest in con.execute(
        """SELECT job_id,team,status,jobs.score,note,digest FROM jobs JOIN teams ON owner=id ORDER BY job_id"""
    ):
        value = f"{100 * score:.2f}%" if score is not None else status
        print(
            f"#{jid} | {team} | {value} | {'starter' if digest == starter else ''} | {note!r}"
        )
