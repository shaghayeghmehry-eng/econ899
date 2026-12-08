import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config import ROOT, RAW, CLEAN, RESULTS, YEARS
import pandas as pd
CLEAN.mkdir(parents=True,exist_ok=True)
for pid in ('11100223','18100004'):
    df=pd.read_csv(RAW/f'{pid}.csv',low_memory=False)
    df=df[df.GEO=='Canada'].copy()
    if pid=='11100223':
        df=df[df.REF_DATE.isin(YEARS) & (df.Statistic=='Average expenditure per household')]
        assert set(df.REF_DATE)==set(YEARS)
    else:
        df=df[pd.to_datetime(df.REF_DATE).dt.year.isin(YEARS)]
    df.to_csv(CLEAN/f'{pid}.csv',index=False)
