import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config import ROOT, RAW, CLEAN, RESULTS, YEARS
import shutil
shutil.copyfile(RESULTS/"intermediate"/'real_index_chained.png',RESULTS/"Figure03.png")
