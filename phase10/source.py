"""Read a verified subset of personal maps. Run via Python 3.13 -B."""
from pathlib import Path
import sys, json
ROOT=Path(__file__).resolve().parent
LAB=ROOT.parent
sys.path[:0]=[str(LAB/'phase9'),str(LAB/'phase7')]
import local
from engine import VOC,bfc,bf,read,sha
from functools import lru_cache
import numpy as np
def loc(q):return (int(q.findtext('c') or q.findtext('collumn')),int(q.findtext('r') or q.findtext('row')))
