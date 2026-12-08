import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config import ROOT, RAW, CLEAN, RESULTS, YEARS
import pandas as pd
import numpy as np
DATA=CLEAN; OUT=RESULTS; OUT.mkdir(exist_ok=True)
years=[2010,2011,2012,2013,2014,2015,2016,2017,2019,2021,2023]
groups=['Lowest quintile','Second quintile','Third quintile','Fourth quintile','Highest quintile','All quintiles']
q='Before-tax household income quintile'; c='Household expenditures, summary-level categories'
s=pd.read_csv(DATA/'11100223.csv',low_memory=False)
s=s[(s.GEO=='Canada') & (s.Statistic=='Average expenditure per household') & (s[c]=='Total current consumption') & s.REF_DATE.isin(years)]
assert len(s)==66 and not s.duplicated([q,'REF_DATE']).any() and s.VALUE.notna().all()
p=s.pivot(index=q,columns='REF_DATE',values='VALUE'); d=pd.read_csv(OUT/'intermediate'/'decomposition.csv'); d=d[d.window=='2019-2023'].set_index('group'); g=pd.read_csv(OUT/'intermediate'/'gic_windows.csv'); g=g[g.window=='2019-2023'].set_index('group')
t2=pd.DataFrame({'Nominal spending growth (%)':100*(p[2023]/p[2019]-1),'Price index growth (%)':d.inflation_own_pct,'Real consumption growth (%)':g.cumulative_real_growth_pct}).loc[groups]; t2.index.name='Income quintile'; t2.to_csv(OUT/'Table02.csv',float_format='%.2f')
assert np.allclose(100*((1+t2.iloc[:,0]/100)/(1+t2.iloc[:,1]/100)-1),t2.iloc[:,2])
print(t2.round(2).to_string())
