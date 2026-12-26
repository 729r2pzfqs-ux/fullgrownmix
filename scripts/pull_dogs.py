#!/usr/bin/env python3
"""Fetches approved dogs into data/dogs.json. Does nothing until API_URL is set."""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from generate import API_URL, DATA, EXPORT_URL  # noqa: E402

if not API_URL:
    sys.exit("API_URL is not set in generate.py, nothing to fetch")
req = urllib.request.Request((EXPORT_URL or API_URL) + "/api/dogs.json", headers={"User-Agent": "site-build"})
with urllib.request.urlopen(req, timeout=60) as r:
    dogs = json.load(r)
dogs.sort(key=lambda d: d["id"])
(DATA / "dogs.json").write_text(json.dumps(dogs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"{len(dogs)} dogs")
