#!/usr/bin/env python3
"""Fetch the photos in data/photos.yaml from Wikimedia Commons and crop each to
a square of up to 640 px in static/photos/. Existing photos are kept unless named:

    python3 scripts/get_photos.py [mix ...]
"""
import hashlib
import io
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml
from PIL import Image, ImageCms, ImageOps

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "static" / "photos"
SIDE = 640


def address(p):
    """Commons sorts files into folders by the MD5 of the name."""
    name = p["file"].replace(" ", "_")
    h, q = hashlib.md5(name.encode()).hexdigest(), urllib.parse.quote(name)
    return f"https://thumb.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{q}/{p.get('width', 960)}px-{q}"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "photo-fetch-script/1.0"})
    for last in (False, False, True):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or last:
                raise
            time.sleep(min(int(e.headers.get("Retry-After") or 15), 40))


def srgb(im):
    icc = im.info.get("icc_profile")
    im = ImageOps.exif_transpose(im)
    if icc:
        im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"),
                                       outputMode="RGB")
    return im.convert("RGB")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    photos = yaml.safe_load((ROOT / "data" / "photos.yaml").read_text(encoding="utf-8"))
    for slug, p in photos.items():
        target = OUT / f"{slug}.webp"
        if target.exists() and slug not in sys.argv[1:]:
            continue
        im = srgb(Image.open(io.BytesIO(get(address(p)))))
        cx, cy, share = p["crop"]
        side = min(im.size) * share
        x = min(max(cx * im.width - side / 2, 0), im.width - side)
        y = min(max(cy * im.height - side / 2, 0), im.height - side)
        size = min(SIDE, round(side))
        im.resize((size, size), Image.LANCZOS, box=(x, y, x + side, y + side)).save(target, quality=80, method=6)
        print(slug, im.size, target.stat().st_size // 1024, "KB", flush=True)
        time.sleep(1)


if __name__ == "__main__":
    main()
