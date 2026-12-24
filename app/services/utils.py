from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import os
import uuid
from pathlib import Path
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename
from flask import current_app, request
from sqlalchemy import select
from app.extensions import db



SWEDEN_TZ = ZoneInfo("Europe/Stockholm")


# -------------------------------------------------
# HJÄLPFUNKTIONER
# -------------------------------------------------

def utc_now():
    return datetime.now(timezone.utc)


# Säkerställer att datetime är timezone-aware (UTC)
def utcify(dt):
    if dt is None:
        return None

    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)

    return dt


# Konverterar svensk lokal tid till UTC
def local_to_utc(dt):
    if dt is None:
        return None

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=SWEDEN_TZ)

    return dt.astimezone(timezone.utc)

# Sparar en uppladdad bildfil för en fråga, konverterar den till WebP och returnerar metadata.
def save_image(file, subfolder="questions"):
    if not file or not file.filename:
        return None

    try:
        image = Image.open(file)
        max_pixels = 20_000_000
        if image.width * image.height > max_pixels:
            raise ValueError("Bilden har för hög upplösning.")
        image.verify()
    except (UnidentifiedImageError, OSError):
        raise ValueError("Filen är inte en giltig bild.")

    file.stream.seek(0)
    image = Image.open(file)

    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGB")

    max_size = 2000
    image.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)

    upload_dir = Path(current_app.config["UPLOAD_FOLDER"]) / subfolder
    upload_dir.mkdir(parents=True, exist_ok=True)

    original_name = secure_filename(file.filename)
    storage_name = f"{uuid.uuid4().hex}.webp"
    filepath = upload_dir / storage_name

    image.save(filepath, "WEBP", quality=75, method=6)

    return {
        "name": original_name,
        "filepath": str(filepath),
        "mime_type": "image/webp",
        "size_bytes": filepath.stat().st_size,
    }
