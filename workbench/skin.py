"""Portable preview does not require extracted game textures."""
from threading import Lock
skin_lock=Lock()

def skin_json(scripts):
    return b'{}'
