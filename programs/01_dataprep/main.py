import subprocess, sys
from pathlib import Path
for name in ['01_clean_data.py']:
    subprocess.check_call([sys.executable,str(Path(__file__).resolve().parent/name)])
