#!/bin/sh
# Run the test suite (and the lint checks) in the test image, the way the app
# runs: non-root, read-only root filesystem, no network. The tests use SQLite.
#
# Usage: test/run-tests.sh <test image>
#
# Writes the reports for SonarQube/Jenkins to $REPORTS_DIR (default
# test-reports/): coverage.xml and junit.xml.
#
# No bind mounts: on Jenkins the agent runs in a container, so its workspace
# does not exist for the Docker daemon.
set -eu

IMAGE="$1"
NAME="${TESTS_NAME:-art17-tests-$$}"
REPORTS="$NAME-reports"
REPORTS_DIR="${REPORTS_DIR:-test-reports}"

cleanup() {
  docker rm -f -v "$REPORTS" > /dev/null 2>&1 || true
  docker volume rm "$REPORTS" > /dev/null 2>&1 || true
}
trap cleanup EXIT

# The reports go to a volume, writable by the app user, copied out at the end.
docker volume create "$REPORTS" > /dev/null
docker run --rm -v "$REPORTS:/reports" --user 0 --entrypoint python "$IMAGE" \
  -c "import os; os.chown('/reports', 10001, 10001)"

run() {
  docker run --rm --network none --read-only --tmpfs /tmp \
    -v "$REPORTS:/reports" \
    -e COVERAGE_FILE=/reports/.coverage \
    -e EEA_PASSWORD_RESET= \
    --entrypoint python "$IMAGE" "$@"
}

run -m flake8 art17 testsuite

rc=0
run -m pytest testsuite -p no:cacheprovider -q \
  --cov --cov-report=xml:/reports/coverage.xml --cov-report=term:skip-covered \
  --junitxml=/reports/junit.xml || rc=$?

# copy the reports out (also when tests failed)
rm -rf "$REPORTS_DIR" && mkdir -p "$REPORTS_DIR"
docker create --name "$REPORTS" -v "$REPORTS:/reports" "$IMAGE" > /dev/null
docker cp "$REPORTS:/reports/." "$REPORTS_DIR/"
rm -f "$REPORTS_DIR/.coverage"
ls -l "$REPORTS_DIR"

exit $rc
