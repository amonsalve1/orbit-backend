import os
import uuid

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads")


def save(file, extension):
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    name = uuid.uuid4().hex + extension
    file.save(os.path.join(UPLOAD_DIR, name))
    return "/uploads/" + name
