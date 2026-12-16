#!/opt/venv/bin/python
"""Docker HEALTHCHECK: GET $SCRIPT_NAME/healthz answers 200 (no database
access, see art17/health.py)."""

import os
import sys
import urllib.request

port = os.environ.get("PORT", "5000")
prefix = os.environ.get("SCRIPT_NAME", "").rstrip("/")
try:
    urllib.request.urlopen(f"http://127.0.0.1:{port}{prefix}/healthz", timeout=4)
except Exception as e:
    print(e)
    sys.exit(1)
