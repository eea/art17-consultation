#!/bin/sh
# Start the image the way production runs it (non-root, read-only root
# filesystem, Postgres, static files volume, SCRIPT_NAME prefix,
# gunicorn) and check that it serves.
#
# Usage: test/smoke.sh <image>
#
# No bind mounts: on Jenkins the agent runs in a container, so its workspace
# does not exist for the Docker daemon. Requests are made from inside the app
# container, so no port is published on the host.
set -eu

IMAGE="$1"
# the version production runs
POSTGRES_IMAGE="${POSTGRES_IMAGE:-postgres:13-alpine}"
NAME="${SMOKE_NAME:-art17-smoke-$$}"
NET="$NAME-net"
DB="$NAME-db"
APP="$NAME-app"
STATIC="$NAME-static"

cleanup() {
  docker rm -f -v "$APP" "$DB" > /dev/null 2>&1 || true
  docker volume rm "$STATIC" > /dev/null 2>&1 || true
  docker network rm "$NET" > /dev/null 2>&1 || true
}
fail() {
  echo "SMOKE TEST FAILED: $1" >&2
  echo "----- app logs -----" >&2
  docker logs "$APP" >&2 2>&1 || true
  exit 1
}
wait_healthy() {
  echo "Waiting for $1 to become healthy..."
  status=""
  for _ in $(seq 150); do
    status=$(docker inspect -f '{{.State.Status}} {{.State.Health.Status}}' "$1")
    case "$status" in
      "running healthy") return 0 ;;
      exited* | dead* | *unhealthy) fail "$1 is '$status'" ;;
    esac
    sleep 2
  done
  fail "$1 not healthy after 5 minutes ('$status')"
}
trap cleanup EXIT

docker network create "$NET" > /dev/null
# Hosts are short network aliases: the container names hold the Jenkins build tag
# and can be longer than a DNS label (63 characters), which does not resolve.
docker run -d --name "$DB" --network "$NET" --network-alias db \
  -e POSTGRES_USER=art17 -e POSTGRES_PASSWORD=art17 -e POSTGRES_DB=art17 \
  "$POSTGRES_IMAGE" > /dev/null

# MIGRATE is not used: the first migration loads a database dump that is no
# longer in the repository, so an empty database cannot be migrated. The
# tables are created from the models and stamped with the latest migration.
# A new named volume is filled from the image, like the static files volume
# shared with nginx in production.
docker run -d --name "$APP" --network "$NET" \
  --read-only --tmpfs /tmp \
  -v "$STATIC:/var/local/static" \
  -e POSTGRES_ADDR=db -e DB_SCHEMA=postgresql -e DB_HOST=db \
  -e DB_USER=art17 -e DB_PASS=art17 -e DB_NAME=art17 -e BIND_NAME=art17 \
  -e SECRET_KEY="smoke-test-$$" -e SCRIPT_NAME=/article17 \
  -e COLLECT_STATIC=yes \
  "$IMAGE" > /dev/null
wait_healthy "$APP"

py() { docker exec "$APP" python -c "$1"; }
[ "$(py 'import os; print(os.getuid())')" != "0" ] || fail "the app runs as root"
# a shell for debugging: docker exec -it <container> bash
for tool in sh bash; do
  docker exec "$APP" "$tool" -c true || fail "the image has no $tool"
done
py "open('/var/local/art17/x', 'w')" 2> /dev/null \
  && fail "the application directory is writable"
# the per-build docker login of Jenkins (registry credentials) must not be in the image
py "import os, sys; sys.exit(not os.path.exists('/var/local/art17/.docker'))" \
  && fail "the image contains .docker/ (registry credentials)"
py "import glob, sys; sys.exit(not glob.glob('/var/local/art17/*.sql'))" \
  && fail "the image contains database dumps"
py "import os, sys; sys.exit(not os.path.isfile('/var/local/static/gen/static.js'))" \
  || fail "the static files (with the JS bundle) were not copied to the volume"
py "import os, sys; sys.exit(os.readlink('/var/local/static/maps') != '/var/local/art17-data/maps')" \
  || fail "static/maps is not a link to the maps volume"
docker logs "$APP" 2>&1 | grep -q "WARNING: could not update the static files" \
  && fail "the static files volume could not be updated"
# admin uploads go to /tmp
py "import os; os.makedirs('/tmp/uploads', exist_ok=True); open('/tmp/uploads/.smoke', 'w')" \
  || fail "cannot write admin uploads"
# the tables, from the models (see MIGRATE above), and the minimum the pages
# need: one dataset and the config row
docker exec -i "$APP" python - << 'EOF_PY' > /dev/null || fail "cannot create the tables in Postgres"
from art17.app import create_app
from art17.models import Config, Dataset, db

app = create_app()
with app.app_context():
    db.create_all()
    db.session.add(Dataset(id=1, name="2019-2024", schema="2024"))
    db.session.add(Config(id=1, default_dataset_id=1, default_public_dataset_id=1))
    db.session.commit()
EOF_PY
docker exec "$APP" python -m flask db stamp head > /dev/null 2>&1 || fail "flask db stamp head"
docker exec "$APP" python -m flask db current 2> /dev/null | grep -q "(head)" \
  || fail "the database is not at the latest migration"

# expected status code, path
docker exec -i "$APP" python - << 'EOF_PY' || fail "HTTP checks"
import sys
import urllib.error
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)

CHECKS = [
    # gunicorn answers only under SCRIPT_NAME
    (200, "/article17/healthz"),
    (200, "/article17/auth/login"),
    (200, "/article17/static/gen/static.js"),
    (200, "/article17/"),
    (403, "/article17/auth/users"),  # admins only
    (404, "/article17/admin/"),  # admins only
    (404, "/article17/temp.html"),  # removed
]

failed = False
for expected, path in CHECKS:
    try:
        status = opener.open("http://127.0.0.1:5000" + path, timeout=30).status
    except urllib.error.HTTPError as e:
        status = e.code
    ok = status == expected
    failed = failed or not ok
    print(f"{'ok  ' if ok else 'FAIL'} {path} -> {status} (expected {expected})")

# with ASSETS_DEBUG off, the pages use the JS bundle built with the image
page = opener.open("http://127.0.0.1:5000/article17/auth/login", timeout=30).read()
if b"/article17/static/gen/static.js" not in page:
    print("FAIL the login page does not use the JS bundle")
    failed = True
sys.exit(1 if failed else 0)
EOF_PY

echo "Smoke test passed"
