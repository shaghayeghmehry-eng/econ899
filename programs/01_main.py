import subprocess, sys
from config import ROOT
for folder in ('01_dataprep','02_analysis','03_appendix'):
    subprocess.check_call([sys.executable,str(ROOT/'programs'/folder/'main.py')],cwd=ROOT)
print('Replication complete.')
