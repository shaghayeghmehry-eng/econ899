import subprocess, sys, zipfile, hashlib
from config import ROOT, RAW, CLEAN, RESULTS
subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-r', str(ROOT/'requirements.txt')])
for p in (RAW,CLEAN,RESULTS): p.mkdir(parents=True,exist_ok=True)
for pid in ('11100223','18100004'):
    dest=RAW/f'{pid}.csv'
    with zipfile.ZipFile(RAW/f'{pid}.zip') as z, z.open(f'{pid}.csv') as src, dest.open('wb') as out:
        import shutil
        shutil.copyfileobj(src,out)
    expected=dict(line.split()[::-1] for line in (RAW/'sha256.txt').read_text().splitlines())[dest.name]
    assert hashlib.sha256(dest.read_bytes()).hexdigest()==expected, f'Checksum mismatch: {dest}'
print('Setup completed.')
