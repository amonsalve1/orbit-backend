"""Saves uploaded photos and voice memos to disk."""

import os
import uuid

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads")


def save(file, extension):
    """Saves the file under a random name and returns the path it is served at."""
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    name = uuid.uuid4().hex + extension
    file.save(os.path.join(UPLOAD_DIR, name))
    return "/uploads/" + name
