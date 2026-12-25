"""Mac-hosted exam. Run one Uvicorn worker per exam database."""

import os

os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"

import asyncio
import hashlib
import json
import logging
import secrets
import sqlite3
import threading
import time
import unicodedata
from collections import deque
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.exceptions import RequestValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.middleware.gzip import GZipMiddleware

import arena
import dataset
import evaluator
import model

HERE = Path(__file__).resolve().parent
HOME = Path(
    os.environ.get(
        "EXAM_HOME", Path.home() / "Library/Application Support/Data4AI-Connect4"
    )
)
WEB = HERE / "web"
LOG = logging.getLogger("uvicorn.error")
TARGET = json.loads((HERE / "leaderboard_state.json").read_text())["entries"][
    "Instructor Policy"
]["score"]
POLICIES = {}
WAKE = threading.Event()
STOP = threading.Event()
AUTH_FAILURES = {}
SLOTS = asyncio.Semaphore(3)
HISTORY_SLOTS = asyncio.Semaphore(2)
ACTIVE = "status IN ('queued','running')"


@contextmanager
def db():
    con = sqlite3.connect(HOME / "exam.sqlite3", timeout=10)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def initialize():
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    with db() as con:
        con.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS teams (
          id TEXT PRIMARY KEY, team TEXT UNIQUE, salt BLOB, secret BLOB,
          best_job INTEGER, score REAL, attempts INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS jobs (
          job_id INTEGER PRIMARY KEY, owner TEXT, status TEXT, note TEXT,
          digest TEXT, data BLOB, num_rows INTEGER, num_unique INTEGER, score REAL,
          created INTEGER DEFAULT (unixepoch()), finished INTEGER, filename TEXT);
        CREATE INDEX IF NOT EXISTS job_state ON jobs(status,job_id);
        CREATE INDEX IF NOT EXISTS job_owner ON jobs(owner,digest);
        CREATE VIEW IF NOT EXISTS matching_submissions AS
          SELECT a.job_id AS first_job, b.job_id AS second_job, a.owner, b.owner AS other_team
          FROM jobs a JOIN jobs b ON a.digest=b.digest AND a.owner!=b.owner AND a.job_id<b.job_id;
        UPDATE jobs SET status='queued' WHERE status='running';
        """)
        # Older exams kept only the numeric arrays. NULL means no filename was recorded.
        if "filename" not in {row["name"] for row in con.execute("PRAGMA table_info(jobs)")}:
            con.execute("ALTER TABLE jobs ADD COLUMN filename TEXT")
    POLICIES.clear()
    arena.games.clear()


def worker():
    with db() as con:
        winners = con.execute(
            "SELECT t.team,j.data FROM teams t JOIN jobs j ON j.job_id=t.best_job"
        ).fetchall()
    for name, blob in winners:
        if STOP.is_set():
            return
        try:
            b, a, _ = dataset.parse(blob)
            POLICIES[name] = model.train_policy(b, a, name=name)[0]
        except Exception:
            LOG.exception("Could not restore a previous arena model")
    while not STOP.is_set():
        WAKE.clear()
        with db() as con:
            job = con.execute("""SELECT j.*, t.team FROM jobs j JOIN teams t ON j.owner=t.id
                                 WHERE status='queued' ORDER BY job_id LIMIT 1""").fetchone()
            if job:
                con.execute(
                    "UPDATE jobs SET status='running' WHERE job_id=?", (job["job_id"],)
                )
        if not job:
            WAKE.wait(2)
            continue
        jid, name = job["job_id"], job["team"]
        try:
            b, a, _ = dataset.parse(job["data"])
            policy, _ = model.train_policy(b, a, name=name)
            score = round(float(evaluator.evaluate_hidden(policy)["score"]), 4)
            with db() as con:
                con.execute(
                    "UPDATE jobs SET status='done', score=?, finished=unixepoch() WHERE job_id=?",
                    (score, jid),
                )
                best = con.execute(
                    """UPDATE teams SET best_job=?,score=? WHERE id=?
                                     AND (score IS NULL OR score<?)""",
                    (jid, score, job["owner"], score),
                ).rowcount
                con.execute(
                    "UPDATE teams SET attempts=attempts+1 WHERE id=?", (job["owner"],)
                )
            if best:
                POLICIES[name] = policy
        except Exception:
            LOG.exception("Evaluation failed on job %d", jid)
            with db() as con:
                con.execute(
                    "UPDATE jobs SET status='error',finished=unixepoch() WHERE job_id=?",
                    (jid,),
                )


@asynccontextmanager
async def lifespan(app):
    import fcntl

    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (HOME / ".worker").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        initialize()
        STOP.clear()
        task = threading.Thread(target=worker, daemon=True)
        task.start()
        try:
            yield
        finally:
            STOP.set()
            WAKE.set()
            await run_in_threadpool(task.join)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1500)


@app.middleware("http")
async def guard(request, call_next):
    if request.method == "POST":
        is_upload = request.url.path in ("/api/submit", "/api/my-submissions")
        limit = dataset.MAX_BYTES + 8192 if is_upload else 2048
        length = request.headers.get("content-length", "")
        if (
            not length.isdigit()
            or len(length) > 9
            or int(length) > limit
            or "transfer-encoding" in request.headers
        ):
            return JSONResponse({"detail": "Request too large or missing length."}, 413)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Use the exam page."}, 403)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
        }
    )
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse({"detail": "Invalid request."}, 400)


def credentials(raw, code):
    name = " ".join(unicodedata.normalize("NFKC", raw).split())
    key = name.casefold()
    compact = "".join(x for x in key if x.isalnum())
    if (
        not 1 <= len(name) <= 40
        or not compact
        or not all(x.isalnum() or x in " ._-" for x in name)
        or compact
        in {
            "instructorpolicy",
            "boss",
            "baselinestarter",
            "instructor",
            "admin",
            "преподаватель",
            "организатор",
        }
    ):
        raise HTTPException(
            400,
            "Choose a team name with 1–40 letters, numbers, spaces, dots or dashes.",
        )
    if not 6 <= len(code) <= 100 or not code.strip():
        raise HTTPException(400, "Choose a private passphrase of 6–100 characters.")
    with db() as con:
        team = con.execute("SELECT * FROM teams WHERE id=?", (key,)).fetchone()
    salt = team["salt"] if team else secrets.token_bytes(16)
    if team:
        now = time.monotonic()
        attempts = AUTH_FAILURES.setdefault(key, deque(maxlen=10))
        if len(attempts) == 10 and now - attempts[0] < 60:
            raise HTTPException(429, "Too many incorrect passphrases. Wait a minute.")
    digest = hashlib.scrypt(code.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    if team and not secrets.compare_digest(digest, team["secret"]):
        attempts.append(now)
        raise HTTPException(
            403,
            "That name is taken. Enter the original passphrase or use another name.",
        )
    return key, name, salt, digest


def enqueue(auth, raw, note, filename=None):
    key, name, salt, secret = auth
    try:
        boards, actions, stats = dataset.parse(raw)
    except dataset.DatasetError as e:
        raise HTTPException(400, str(e)) from e
    fingerprint = dataset.fingerprint(boards, actions)
    # Persist only the two numeric arrays, stripped of any uploaded ZIP metadata.
    import io
    import numpy as np

    cleaned = io.BytesIO()
    np.savez_compressed(cleaned, boards=boards, actions=actions)
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            "INSERT OR IGNORE INTO teams(id,team,salt,secret) VALUES(?,?,?,?)",
            (key, name, salt, secret),
        )
        team = con.execute("SELECT * FROM teams WHERE id=?", (key,)).fetchone()
        if not secrets.compare_digest(secret, team["secret"]):
            raise HTTPException(409, "This team was just registered. Please retry.")
        if con.execute(
            "SELECT 1 FROM jobs WHERE owner=? AND digest=? AND status!='error'",
            (key, fingerprint),
        ).fetchone():
            raise HTTPException(
                409, "This dataset or its mirror is already registered for your team."
            )
        pending = con.execute(f"SELECT count(*) FROM jobs WHERE {ACTIVE}").fetchone()[0]
        own = con.execute(
            f"SELECT count(*) FROM jobs WHERE {ACTIVE} AND owner=?", (key,)
        ).fetchone()[0]
        if pending >= 100 or own >= 3:
            raise HTTPException(429, "Queue full. Wait for a result and try again.")
        jid = con.execute(
            """INSERT INTO jobs(owner,status,note,digest,data,num_rows,num_unique,filename)
                   VALUES(?,'queued',?,?,?,?,?,?)""",
            (
                key,
                note,
                fingerprint,
                cleaned.getvalue(),
                stats["num_rows"],
                stats["num_unique"],
                filename_label(filename) if filename else None,
            ),
        ).lastrowid
    WAKE.set()
    return {
        "job_id": jid,
        "team": team["team"],
        "status": "queued",
        "queue_position": pending + 1,
        "num_rows": stats["num_rows"],
        "num_unique": stats["num_unique"],
    }


@app.post("/api/submit", status_code=202)
async def submit(request: Request):
    if SLOTS.locked():
        raise HTTPException(429, "Server busy. Retry shortly.")
    async with (
        SLOTS,
        request.form(max_files=1, max_fields=3, max_part_size=1024) as form,
    ):
        file = form.get("file")
        if not isinstance(file, UploadFile) or not (
            file.filename or ""
        ).lower().endswith(".npz"):
            raise HTTPException(400, "Choose one .npz dataset per request.")
        if set(form.keys()) - {"team", "code", "note", "file"} or len(form) != len(
            form.multi_items()
        ):
            raise HTTPException(400, "Unexpected form fields.")
        auth = await run_in_threadpool(
            credentials, form.get("team", ""), form.get("code", "")
        )
        return await run_in_threadpool(
            enqueue,
            auth,
            await file.read(dataset.MAX_BYTES + 1),
            form.get("note", "").strip()[:120],
            file.filename,
        )


def filename_label(value):
    """Store a display label only. Never use an upload name as a path."""
    name = unicodedata.normalize("NFC", value).replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if unicodedata.category(c) not in {"Cc", "Cf", "Cs"}).strip()
    return name if len(name) <= 255 else name[:246] + "…" + name[-8:]


def matching_attempt(con, owner, raw):
    """Compare parsed training arrays, including their order. Do not enqueue or save."""
    try:
        boards, actions, _ = dataset.parse(raw)
    except dataset.DatasetError as exc:
        raise HTTPException(422, "Invalid dataset.") from exc
    # Use the existing index for lookup, then distinguish an actual match from a
    # reordered/reflected copy, which can produce a different fitted policy.
    candidates = con.execute(
        """SELECT job_id,data FROM jobs WHERE owner=? AND digest=?
           ORDER BY (status='done') DESC, job_id DESC""",
        (owner, dataset.fingerprint(boards, actions)),
    )
    similar = False
    for row in candidates:
        previous, moves, _ = dataset.parse(row["data"])
        if (boards == previous).all() and (actions == moves).all():
            return {"job_id": row["job_id"], "same_examples": True}
        similar = True
    return {"job_id": None, "same_examples": similar}


def private_history(name, code, raw):
    # The shared verifier also rate limits unsuccessful attempts. Unknown names
    # cannot create a team here, and no caller-supplied job ID is accepted.
    key, _, _, verified = credentials(name, code)
    with db() as con:
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        team = con.execute(
            "SELECT team,secret,best_job FROM teams WHERE id=?", (key,)
        ).fetchone()
        if not team or not secrets.compare_digest(team["secret"], verified):
            raise HTTPException(403, "Check team name and passphrase.")
        match = matching_attempt(con, key, raw) if raw is not None else None
        attempts = con.execute(
            """SELECT job_id,filename,num_rows,status,score,
                      strftime('%H:%M:%S',created,'unixepoch','localtime') AS time
               FROM jobs WHERE owner=? ORDER BY job_id DESC""", (key,)
        )
        return {
            "team": team["team"],
            "best_job": team["best_job"],
            "jobs": [dict(row) for row in attempts],
            "match": match,
        }


@app.post("/api/my-submissions")
async def my_submissions(request: Request):
    if HISTORY_SLOTS.locked():
        raise HTTPException(429, "Retry shortly.")
    async with (
        HISTORY_SLOTS,
        request.form(max_files=1, max_fields=2, max_part_size=1024) as form,
    ):
        name, code = form.get("team"), form.get("code")
        if (not isinstance(name, str) or not isinstance(code, str)
                or set(form) - {"team", "code", "file"}
                or len(form) != len(form.multi_items())):
            raise HTTPException(400, "Check team name and passphrase.")
        raw = None
        if "file" in form:
            file = form["file"]
            if not isinstance(file, UploadFile) or not (file.filename or "").lower().endswith(".npz"):
                raise HTTPException(422, "Choose one .npz file.")
            raw = await file.read(dataset.MAX_BYTES + 1)
        return await run_in_threadpool(private_history, name, code, raw)


@app.get("/api/leaderboard")
def leaderboard():
    with db() as con:
        rows = [
            dict(r)
            for r in con.execute("""SELECT team,t.score,attempts AS submissions, num_rows,num_unique,
           strftime('%H:%M:%S',finished,'unixepoch','localtime') AS updated_at
           FROM teams t JOIN jobs j ON t.best_job=j.job_id ORDER BY t.score DESC, j.job_id""")
        ]
        nano_rows = [
            dict(r)
            for r in con.execute("""
                WITH eligible AS (
                    SELECT owner, score, num_rows, num_unique, finished, job_id,
                           COUNT(*) OVER (PARTITION BY owner) AS submissions,
                           ROW_NUMBER() OVER (PARTITION BY owner ORDER BY score DESC, job_id) AS place
                    FROM jobs
                    WHERE status='done' AND num_rows BETWEEN 50 AND 499
                )
                SELECT t.team, j.score, j.submissions, j.num_rows, j.num_unique,
                       strftime('%H:%M:%S',j.finished,'unixepoch','localtime') AS updated_at
                FROM eligible j JOIN teams t ON j.owner=t.id
                WHERE j.place=1 ORDER BY j.score DESC, j.job_id""")
        ]
        active = [
            dict(j)
            for j in con.execute(f"""SELECT job_id,team,status,num_rows FROM jobs JOIN teams ON owner=id
                                           WHERE {ACTIVE} ORDER BY job_id""")
        ]
        recent = [
            dict(j)
            for j in con.execute("""SELECT job_id,team,status,num_rows,jobs.score FROM jobs JOIN teams ON owner=id
                                    WHERE status IN ('done','error') ORDER BY job_id DESC LIMIT 8""")
        ]
    return {
        "rows": rows,
        "target": TARGET,
        "challenge_target": 0.8223,
        "nano_target": 0.7533,
        "nano_rows": nano_rows,
        "queue": active + recent,
        "pending_count": len(active),
        "teams": sorted(POLICIES),
    }


@app.post("/api/play/start")
def start_game(req: arena.Start):
    return arena.start(req, POLICIES)


@app.post("/api/play/move")
def play(req: arena.Move):
    return arena.move(req)


@app.get("/download/student_kit.zip")
def kit():
    return Response(
        dataset.package(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="student_kit.zip"'},
    )


@app.get("/")
def home():
    return FileResponse(WEB / "index.html")


@app.get("/play")
def play_page():
    return FileResponse(WEB / "play.html")


@app.get("/assets/{asset}")
def asset(asset: str):
    if asset not in {
        "style.css",
        "home.js",
        "arena.js",
        "three.js",
        "OrbitControls.js",
        "three.LICENSE.txt",
        "mark.svg",
    }:
        raise HTTPException(404)
    return FileResponse(WEB / asset)
