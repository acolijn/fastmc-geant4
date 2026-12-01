"""Python tests that need no Geant4: run with `pytest tests/python`."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "analysis")]
