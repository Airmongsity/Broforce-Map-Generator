"""Adapters. Import the live libraries without changing outputs in earlier phases."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent
LAB=ROOT.parent
sys.path.insert(1,str(LAB/'phase8'))
from forge import *
from pathfinder import AIR
from engine import VOC
