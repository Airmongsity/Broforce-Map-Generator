"""Compatibility import for the existing launcher, saved workspaces and tests."""
import sys
from pathlib import Path
sys.path.insert(1,str(Path(__file__).resolve().parent.parent))
from brogen.backend import *
