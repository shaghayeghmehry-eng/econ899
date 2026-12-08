import subprocess, sys
from pathlib import Path
for name in ['00_compute.py', 'Table01.py', 'Table02.py', 'Figure01.py', 'Figure02.py', 'Figure03.py']:
    subprocess.check_call([sys.executable,str(Path(__file__).resolve().parent/name)])
