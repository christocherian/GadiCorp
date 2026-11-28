import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))   # serial_bridge.py
sys.path.insert(0, str(HERE))          # fakes.py
