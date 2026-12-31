import pandas as pd, pathlib, json
base=pathlib.Path.home()/'workspace/gray-sky-cities'
df=pd.read_csv(base/'gray-sky-rankings.csv',dtype={'wban':str})
hist=pd.read_csv(base/'data/isd-history.csv',dtype=str)
hist.columns=[c.strip().strip('"') for c in hist.columns]
for c in hist.columns: hist[c]=hist[c].astype(str).str.strip().str.strip('"')
hist['WBAN']=hist.WBAN.str.zfill(5); hist['USAF']=hist.USAF.str.zfill(6)
hist['BEGIN_I']=pd.to_numeric(hist.BEGIN,errors='coerce'); hist['END_I']=pd.to_numeric(hist.END,errors='coerce')
hist['LAT_F']=pd.to_numeric(hist.LAT,errors='coerce'); hist['LON_F']=pd.to_numeric(hist.LON,errors='coerce')
rows=[]
for _,r in df.iterrows():
    wban=r.wban.zfill(5)
    cand=hist[(hist.WBAN==wban)&(hist.LAT_F!=0)]
    # score overlap with 1991-2020
    def overlap(x):
        b=max(x.BEGIN_I,19910101); e=min(x.END_I,20201231)
        return max(0,e-b)
    if len(cand):
        cand=cand.assign(ov=cand.apply(overlap,axis=1)).sort_values(['ov','END_I'],ascending=False)
        m=cand.iloc[0]
        rows.append({**r.to_dict(),'usaf':m.USAF,'isd_name':m['STATION NAME'],'lat':m.LAT_F,'lon':m.LON_F,'isd_begin':m.BEGIN,'isd_end':m.END,'candidates':len(cand)})
    else:
        rows.append({**r.to_dict(),'usaf':None,'candidates':0})
out=pd.DataFrame(rows)
print(out.usaf.isna().sum(),'unmapped of',len(out))
print(out[out.usaf.isna()][['city','state','station','wban']].to_string(index=False))
print(out[out.city.isin(['Seattle','Phoenix','Yuma','Kalispell','Juneau','Chicago'])][['city','station','wban','usaf','isd_name','lat','lon','isd_begin','isd_end','candidates']].to_string(index=False))
out.to_csv(base/'station-map.csv',index=False)
