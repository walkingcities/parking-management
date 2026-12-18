"""Prepare a newly mounted disk, then drop privileges before invoking the application."""

import os
import subprocess
import sys
from pathlib import Path

os.umask(0o077)
data = Path(os.environ["DATA_DIR"])
data.mkdir(parents=True, exist_ok=True)
if os.getuid() == 0:
    os.chown(data, 10001, 10001)
    os.chmod(data, 0o700)
    os.setgroups([])
    os.setgid(10001)
    os.setuid(10001)

if sys.argv[1:] != ["serve"]:
    os.execvp(sys.argv[1], sys.argv[1:])

subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"], check=True)
subprocess.run([sys.executable, "manage.py", "tidy"], check=True)
if not (os.environ.get("PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL")):
    print("Local setup: open your loopback address. Print the private code with ./start")
os.execvp(
    "gunicorn",
    [
        "gunicorn",
        "config.wsgi:application",
        "--bind",
        "0.0.0.0:" + os.getenv("PORT", "8000"),
        "--no-control-socket",
        "--workers",
        "1",
        "--threads",
        "4",
        "--timeout",
        "60",
        "--max-requests",
        "5000",
        "--max-requests-jitter",
        "500",
    ],
)
