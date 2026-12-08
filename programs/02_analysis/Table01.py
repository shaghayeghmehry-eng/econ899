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
t=s.groupby(q).VALUE.agg(['count','mean','std','min','max']).loc[groups]
t.columns=['Survey years','Mean','SD','Minimum','Maximum']; t.index.name='Income quintile'; t.to_csv(OUT/'Table01.csv',float_format='%.2f')
