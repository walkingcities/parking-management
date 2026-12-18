"""Standalone snapshot tool. Only restore archives from a trusted operator."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tarfile
import tempfile
from contextlib import closing
from pathlib import Path

DB = "parking.sqlite3"
KEY = "app.key"
MANIFEST = "manifest.json"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(path):
    with closing(sqlite3.connect(path)) as conn:
        if conn.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Database integrity check failed")
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Broken record links")
        conn.execute("SELECT id FROM parking_property LIMIT 1")
        for expected, photo in conn.execute(
            "SELECT image_hash, image FROM parking_incident WHERE image_hash != ''"
        ):
            if hashlib.sha256(photo).hexdigest() != expected:
                raise ValueError("Evidence checksum failed")


def write_snapshot(source, stream):
    if not (source / DB).is_file() or not (source / KEY).is_file():
        raise FileNotFoundError("No initialized installation found")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        with (
            closing(sqlite3.connect(source / DB)) as original,
            closing(sqlite3.connect(work / DB)) as copy,
        ):
            original.backup(copy)
            # A restored service must require fresh logins and staff invitations.
            copy.execute("PRAGMA secure_delete = ON")
            copy.execute("DELETE FROM django_session")
            copy.execute("DELETE FROM parking_staffinvite")
            copy.execute("DELETE FROM parking_guestlink")
            copy.commit()
        shutil.copyfile(source / KEY, work / KEY)
        check(work / DB)
        manifest = {"format": 1, "files": {name: sha(work / name) for name in [DB, KEY]}}
        (work / MANIFEST).write_text(json.dumps(manifest))
        with tarfile.open(fileobj=stream, mode="w|gz") as archive:
            for name in [DB, KEY, MANIFEST]:
                archive.add(work / name, arcname=name)


def read_snapshot(stream, target=None):
    if target is not None:
        target.mkdir(parents=True, exist_ok=True)
        if any(entry.name != "lost+found" for entry in target.iterdir()):
            raise ValueError("Refusing to overwrite an existing installation. Use a fresh volume.")
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        work = Path(tmp)
        remaining = {DB, KEY, MANIFEST}
        with tarfile.open(fileobj=stream, mode="r|gz") as archive:
            for member in archive:
                if member.name not in remaining or not member.isfile():
                    raise ValueError("Unexpected backup entry")
                remaining.remove(member.name)
                with archive.extractfile(member) as src, (work / member.name).open("xb") as dest:
                    shutil.copyfileobj(src, dest)
        if remaining:
            raise ValueError("Incomplete backup")
        expected = {"format": 1, "files": {name: sha(work / name) for name in [DB, KEY]}}
        if json.loads((work / MANIFEST).read_text()) != expected:
            raise ValueError("Backup checksum failed")
        check(work / DB)
        if target is not None:
            for name in (KEY, DB):
                os.chmod(work / name, 0o600)
                os.link(work / name, target / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["export", "verify", "restore"])
    parser.add_argument("--data", type=Path, default=Path(os.getenv("DATA_DIR", "data")))
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == "export":
        if sys.stdout.isatty():
            parser.error("Redirect the sensitive archive to a private file.")
        write_snapshot(args.data, sys.stdout.buffer)
    else:
        read_snapshot(sys.stdin.buffer, args.data if args.action == "restore" else None)
        print(
            "Snapshot verified."
            if args.action == "verify"
            else "Installation restored and verified."
        )


if __name__ == "__main__":
    main()
