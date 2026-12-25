"""Read only the two supported numeric arrays. Never unpack a user archive to disk."""

import hashlib
import io
import zipfile
from pathlib import Path

import numpy as np
from numpy.lib import format as fmt

import model

MAX_BYTES = 512 * 1024
KIT = Path(__file__).resolve().parents[1] / "student_kit"


class DatasetError(ValueError):
    pass


def read_array(archive, member, board):
    if (
        member.compress_type not in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED)
        or member.file_size > 210000
    ):
        raise DatasetError(
            "Use np.savez or np.savez_compressed with at most 4,000 rows."
        )
    raw = io.BytesIO(archive.read(member))
    version = fmt.read_magic(raw)
    reader = {(1, 0): fmt.read_array_header_1_0, (2, 0): fmt.read_array_header_2_0}.get(
        version
    )
    if reader is None:
        raise DatasetError("Unsupported array format. Save with NumPy.")
    shape, fortran, dtype = reader(raw, max_header_size=1024)
    if not shape or not 50 <= shape[0] <= 4000:
        raise DatasetError("Use 50–4,000 rows.")
    if board:
        if dtype != np.int8 or shape != (shape[0], 6, 7):
            raise DatasetError("boards must be int8 with shape (N, 6, 7).")
    elif dtype.kind != "i" or dtype.itemsize not in (1, 8) or shape != (shape[0],):
        raise DatasetError("actions must be int8 or int64 with shape (N,).")
    # Never allocate an array based on untrusted dimensions.
    return np.frombuffer(raw.read(), dtype=dtype).reshape(
        shape, order="F" if fortran else "C"
    )


def parse(raw):
    if len(raw) > MAX_BYTES:
        raise DatasetError("Maximum file size is 512 KB.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sorted(z.namelist()) != ["actions.npy", "boards.npy"]:
                raise DatasetError(
                    "Include exactly two arrays named boards and actions."
                )
            boards = read_array(z, z.getinfo("boards.npy"), True)
            actions = read_array(z, z.getinfo("actions.npy"), False)
        if len(boards) != len(actions) or (actions < 0).any() or (actions > 6).any():
            raise DatasetError("Provide one column from 0 to 6 for each board.")
        if ((boards < -1) | (boards > 1)).any():
            raise DatasetError("Use only -1, 0 and 1 in boards.")
        if ((boards[:, 0] == 0).sum(axis=1) >= 2).sum() < 10:
            raise DatasetError(
                "Include at least 10 positions with two or more playable columns."
            )
        try:
            stats = model.validate_dataset(boards, actions)
        except ValueError as e:
            raise DatasetError(
                "Check gravity, turn counts, completed games and legal moves."
            ) from e
        return boards, actions.astype(np.int8), stats
    except DatasetError:
        raise
    except Exception as e:
        raise DatasetError("Invalid .npz file. Save arrays with NumPy.") from e


def fingerprint(boards, actions):
    # Private match signal only. Treat mirrored rows and shuffled copies alike.
    rows = sorted(
        min(b.tobytes() + bytes([a]), b[:, ::-1].tobytes() + bytes([6 - int(a)]))
        for b, a in zip(boards, actions)
    )
    return hashlib.sha256(b"".join(rows)).hexdigest()


def package():
    # Never send an old ZIP from disk or recursively include other project files.
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("README.md", "starter.npz"):
            path = KIT / name
            if path.is_symlink() or path.resolve().parent != KIT:
                raise RuntimeError("Unexpected kit file")
            z.writestr(
                zipfile.ZipInfo("student_kit/" + name),
                path.read_bytes(),
                compress_type=zipfile.ZIP_DEFLATED,
            )
    return out.getvalue()
