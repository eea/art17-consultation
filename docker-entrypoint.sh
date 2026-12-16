#!/opt/venv/bin/python
"""Entrypoint of the app container.

A Python script (no shell needed to start the app). The .sh name is kept
because docker-compose and the Helm chart refer to it.

Without arguments: wait for PostgreSQL, then (optionally) run the migrations
(MIGRATE=yes) and refresh the static files volume (COLLECT_STATIC=yes), then
start gunicorn on $PORT (default 5000).

With arguments: a program in the image (ex: bash, python) is run as it is,
anything else is a flask command (ex: `db upgrade`, `user_manager ...`).
"""

import os
import shutil
import socket
import subprocess
import sys
import time

PYTHON = sys.executable
FLASK = [PYTHON, "-m", "flask"]


def env_yes(name):
    return os.environ.get(name, "").lower() in ("yes", "true", "1")


def wait_for_postgres():
    host = os.environ.get("POSTGRES_ADDR") or os.environ.get("DB_HOST") or "postgres"
    port = int(os.environ.get("POSTGRES_PORT", "5432"))
    timeout = int(os.environ.get("POSTGRES_WAIT_SECONDS", "300"))
    deadline = time.monotonic() + timeout
    while True:
        try:
            with socket.create_connection((host, port), timeout=3):
                return
        except OSError:
            if time.monotonic() > deadline:
                sys.exit(f"Postgres at {host}:{port} not reachable after {timeout}s")
            print(
                f"Waiting for Postgres server at '{host}' to accept connections "
                f"on port {port}...",
                flush=True,
            )
            time.sleep(3)


def refresh_static():
    """Copy the static files of the image to the volume served by nginx.

    maps/ and factsheets/ are links to the data volumes (mounted at the same
    paths in the nginx container) and are copied as links."""
    src = os.path.join(os.getcwd(), "art17", "static")
    dst = os.environ.get("STATIC_ROOT", "/var/local/static")
    try:
        for name in ("maps", "factsheets"):
            path = os.path.join(dst, name)
            if os.path.islink(path) or os.path.isfile(path):
                os.remove(path)
        shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
    except OSError as e:
        print(
            f"WARNING: could not update the static files in {dst} "
            f"(is it writable by uid {os.getuid()}?): {e}",
            file=sys.stderr,
            flush=True,
        )


def gunicorn():
    # gthread: long requests (exports, big summaries) do not block the worker
    # heartbeat. The timeout matches nginx's send_timeout (1800s).
    # SCRIPT_NAME (ex: /article17) is read from the environment by gunicorn.
    binary = os.path.join(os.path.dirname(PYTHON), "gunicorn")
    os.execv(
        binary,
        [
            binary,
            "manage:app",
            "--bind",
            f"0.0.0.0:{os.environ.get('PORT', '5000')}",
            "--worker-class",
            "gthread",
            "--workers",
            os.environ.get("GUNICORN_WORKERS", "4"),
            "--threads",
            os.environ.get("GUNICORN_THREADS", "2"),
            "--timeout",
            os.environ.get("GUNICORN_TIMEOUT", "1800"),
            "--graceful-timeout",
            "30",
            "--max-requests",
            "1000",
            "--max-requests-jitter",
            "100",
            "--limit-request-line",
            "8190",
            "--worker-tmp-dir",
            "/dev/shm",
            "--access-logfile",
            "-",
            # no query string, no referer: they can hold tokens (password reset)
            "--access-logformat",
            '%(h)s %(t)s "%(m)s %(U)s %(H)s" %(s)s %(B)s "%(a)s" %(D)sus',
        ],
    )


def main():
    args = sys.argv[1:]
    if args and shutil.which(args[0]):
        os.execvp(args[0], args)

    wait_for_postgres()

    if env_yes("MIGRATE"):
        print("Running DB CMD: python -m flask db upgrade", flush=True)
        subprocess.run([*FLASK, "db", "upgrade"], check=True)

    if env_yes("COLLECT_STATIC"):
        refresh_static()

    if args:
        os.execv(PYTHON, [*FLASK, *args])

    print(f"Serving on port {os.environ.get('PORT', '5000')}", flush=True)
    gunicorn()


if __name__ == "__main__":
    main()
