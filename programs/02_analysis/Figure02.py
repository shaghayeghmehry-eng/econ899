import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config import ROOT, RAW, CLEAN, RESULTS, YEARS
import shutil
shutil.copyfile(RESULTS/"intermediate"/'price_channel.png',RESULTS/"Figure02.png")
