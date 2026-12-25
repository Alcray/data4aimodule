"""Server-owned arena positions. Only moves from an existing match are accepted."""

import secrets
import threading
import time
from collections import OrderedDict

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
import connect4 as c4


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    team: str = Field(min_length=1, max_length=40)
    human_side: int


class Move(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    game: str = Field(min_length=24, max_length=64)
    col: int = Field(ge=0, le=6)
    ply: int = Field(ge=0, le=41)


games = OrderedDict()
lock = threading.Lock()
TTL = 1200


def start(req, policies):
    if req.human_side not in (1, -1) or req.team not in policies:
        raise HTTPException(400, "Select a student model.")
    with lock:
        now = time.monotonic()
        while games and (
            len(games) >= 512 or next(iter(games.values()))["stamp"] < now - TTL
        ):
            games.popitem(last=False)
        token = secrets.token_urlsafe(24)
        game = {
            "board": c4.empty_board(),
            "side": req.human_side,
            "model": policies[req.team],
            "ply": 0,
            "stamp": now,
        }
        games[token] = game
        return update(token, game, None)


def move(req):
    with lock:
        game = games.get(req.game)
        if not game or game["stamp"] < time.monotonic() - TTL or req.ply != game["ply"]:
            raise HTTPException(409, "Start a new game.")
        if game["board"][0, req.col] != 0:
            raise HTTPException(400, "Column full.")
        return update(req.game, game, req.col)


def update(token, g, col):
    side, b = g["side"], g["board"]
    moves = []

    def drop(board, column, player):
        new = c4.drop_piece(board, column, player)
        row = int((board[:, column] == 0).sum()) - 1
        moves.append([row, column, player])
        result = (
            player if c4.has_won(new, player) else (None if c4.legal_moves(new) else 0)
        )
        return new, result

    result = None
    if col is not None:
        b, result = drop(b, col, side)
    if result is None and (col is not None or side == -1):
        ai_col = int(g["model"].act(b * (-side)))
        b, result = drop(b, ai_col, -side)
    g.update(board=b, ply=g["ply"] + len(moves), stamp=time.monotonic())
    if result is not None:
        del games[token]
    else:
        games.move_to_end(token)
    return dict(game=token, board=b.tolist(), moves=moves, ply=g["ply"], result=result)
