import pandas as pd, json, re, pathlib, zipfile, requests, concurrent.futures, collections, math, csv
base=pathlib.Path.home()/'workspace/gray-sky-cities'
data=base/'data'
ccd=json.loads((data/'ccd.json').read_text())
c=pd.read_csv(data/'sub-est2025.csv',encoding='latin1',low_memory=False)
c=c[c.SUMLEV==162].copy()
z=zipfile.ZipFile(data/'2025_Gaz_place_national.zip')
g=pd.read_csv(z.open(z.namelist()[0]),sep='|',dtype=str)
g['GEOID']=g.GEOID.str.zfill(7)
c['GEOID']=c.STATE.astype(str).str.zfill(2)+c.PLACE.astype(str).str.zfill(5)
c=c.merge(g[['GEOID','USPS','INTPTLAT','INTPTLONG']],on='GEOID',how='left')

def norm(s):
    s=s.upper().replace('ST.','SAINT').replace('FT.','FORT').replace('MT.','MOUNT')
    s=re.sub(r'\b(CITY|TOWN|VILLAGE|BOROUGH|MUNICIPALITY|CDP|AP|AIRPORT)\b','',s)
    s=re.sub(r'[^A-Z0-9 ]',' ',s)
    return re.sub(r'\s+',' ',s).strip()
c['norm']=c.NAME.map(norm)
lookup={}
for _,r in c.iterrows(): lookup.setdefault((r.USPS,r.norm),[]).append(r)
by_name={(r.NAME,r.USPS):r for _,r in c.iterrows()}

aliases={
 'JUNEAU, AK':('Juneau city and borough','AK'),
 'ATHENS, GA':('Athens-Clarke County unified government (balance)','GA'),
 'AUGUSTA,GA':('Augusta-Richmond County consolidated government (balance)','GA'),
 'MACON, GA':('Macon-Bibb County','GA'),
 'INDIANAPOLIS, IN':('Indianapolis city (balance)','IN'),
 'LEXINGTON, KY':('Lexington-Fayette urban county','KY'),
 'LOUISVILLE, KY':('Louisville/Jefferson County metro government (balance)','KY'),
 'NASHVILLE, TN':('Nashville-Davidson metropolitan government (balance)','TN'),
 "WASHINGTON NAT'L AP, D.C.":('Washington city','DC'),
 'OMAHA EPPLEY AP, NE':('Omaha city','NE'),
 'GREATER CINCINNATI AP,OH':('Cincinnati city','OH'),
 'MIDDLETOWN/HARRISBURG I APT, PA':('Harrisburg city','PA'),
 'SEATTLE SEA-TAC AP, WA':('Seattle city','WA'),
 'MINNEAPOLIS-ST.PAUL, MN':('Minneapolis city','MN'),
 'HONOLULU,HI':('Urban Honolulu CDP','HI'),
 'DALLAS-FORT WORTH, TX':('Dallas city','TX'),
}
manual_pop={ # 2020 Census CDP populations, Hawaii has no incorporated places in subcounty estimates
 'HILO, HI':('Hilo CDP',44186),
 'KAHULUI, HI':('Kahului CDP',28219),
}
exclude_stations={
 'LOS ANGELES C.O., CA','NEW YORK C.PARK, NY','NEW YORK (JFK AP), NY',
 'SEATTLE C.O., WA','HARRISBURG, PA','OMAHA (NORTH), NE','WASHINGTON DULLES AP, D.C.',
 'MIDLAND-ODESSA, TX','GREENVILLE-SPARTANBURG AP, SC','BRISTOL-JHNSN CTY-KNGSPRT,TN',
 'GREENSBORO-WNSTN-SALM-HGHPT,NC',
}
rows=[]
for r in ccd:
    name=r['name']
    if name in exclude_stations: continue
    if ',' not in name: continue
    city,st=[x.strip().rstrip('.') for x in name.rsplit(',',1)]
    if st in ('PC','PR'): continue
    rec={**r,'station':name,'state':st}
    if name in manual_pop:
        rec['place'],rec['pop']=manual_pop[name]; rec['pop_source']='2020 Census CDP'
    elif name in aliases:
        pname,pst=aliases[name]; m=by_name.get((pname,pst))
        if m is None: print('alias missing',name,pname,pst); continue
        rec.update(place=m.NAME,pop=int(m.POPESTIMATE2025),lat=float(m.INTPTLAT),lon=float(m.INTPTLONG),geoid=m.GEOID,pop_source='Census Vintage 2025 estimate, July 1 2025')
    else:
        city_clean=re.sub(r'\s+(AP|C\.O\.|C\.PARK|DOWNTOWN|\(.*\))$','',city,flags=re.I)
        matches=lookup.get((st,norm(city_clean)),[])
        if len(matches)!=1: continue
        m=matches[0]
        rec.update(place=m.NAME,pop=int(m.POPESTIMATE2025),lat=float(m.INTPTLAT),lon=float(m.INTPTLONG),geoid=m.GEOID,pop_source='Census Vintage 2025 estimate, July 1 2025')
    p=rec['pop']
    rec['tier']='small' if 25000<=p<100000 else 'mid' if 100000<=p<500000 else 'large' if p>=500000 else 'below_small'
    if rec['tier']=='below_small': continue
    rec['city']=re.sub(r'\s+(city|town|village|borough|municipality|CDP)$','',rec['place'],flags=re.I)
    rec['city']=rec['city'].replace(' city and borough','').replace(' municipality','')
    rec['city']=re.sub(r'/.*$','',rec['city']); rec['city']=re.sub(r'\s+\(balance\)$','',rec['city'])
    rec['city']={'Juneau city and':'Juneau','Indianapolis city':'Indianapolis','Urban Honolulu':'Honolulu'}.get(rec['city'],rec['city'])
    rows.append(rec)
print('tier rows',len(rows),collections.Counter(r['tier'] for r in rows))
# dedupe by place+state keep longest cloud record
best={}
for r in rows:
    k=(r['place'],r['state'])
    if k not in best or r['years']>best[k]['years']: best[k]=r
rows=list(best.values())
print('deduped',len(rows),collections.Counter(r['tier'] for r in rows))

cache=data/'ghcn'; cache.mkdir(exist_ok=True)
def fetch(r):
    sid={'24146':'USC00244558','23195':'USW00003145'}.get(r['wban'],'USW000'+r['wban'])
    path=cache/f'{sid}.dly'
    if path.exists() and path.stat().st_size>1000:
        return sid,path.read_bytes(),None
    url=f'https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/{sid}.dly'
    for attempt in range(3):
        try:
            resp=requests.get(url,timeout=90)
            if resp.ok and len(resp.content)>1000:
                path.write_bytes(resp.content); return sid,resp.content,None
            err=f'HTTP {resp.status_code} len {len(resp.content)}'
        except Exception as e:
            err=str(e)
    return sid,None,err

def parse_ghcn(content):
    # returns dict date -> {PRCP,SNOW} 1991-2020, excluding Feb 29
    vals={}
    for line in content.decode(errors='ignore').splitlines():
        if len(line)<21: continue
        try: year=int(line[11:15]); month=int(line[15:17])
        except: continue
        if not (1991<=year<=2020): continue
        elem=line[17:21].strip()
        if elem not in ('PRCP','SNOW'): continue
        for d in range(31):
            start=21+d*8
            raw=line[start:start+5].strip()
            if raw=='' : continue
            try: v=int(raw)
            except: continue
            if v==-9999: continue
            day=d+1
            if month==2 and day==29: continue
            # validate day in month roughly
            if day>30 and month in (4,6,9,11): continue
            if month==2 and day>28: continue
            vals.setdefault((year,month,day),{})[elem]=v
    return vals

with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
    results=list(ex.map(fetch,rows))
for r,(sid,content,err) in zip(rows,results):
    r['ghcn_id']=sid
    if content is None:
        r.update(rain_days=None,snow_days=None,precip_days=None,ghcn_coverage=None,ghcn_error=err)
        print('fetch fail',r['station'],sid,err); continue
    vals=parse_ghcn(content)
    pr=[v for v in vals.values() if 'PRCP' in v]
    sn=[v for v in vals.values() if 'SNOW' in v]
    both=[v for v in vals.values() if 'PRCP' in v and 'SNOW' in v]
    denom=30*365
    r['ghcn_valid_days']=len(both); r['ghcn_coverage']=round(len(both)/denom,4)
    r['prcp_coverage']=round(len(pr)/denom,4); r['snow_coverage']=round(len(sn)/denom,4)
    # Element-specific denominators: SNOW is unreported in many years at warm stations,
    # so requiring both elements on the same day would blank most rain/snow counts.
    r['precip_days']=round(sum(1 for v in pr if v['PRCP']>=3)*365/len(pr),1) if len(pr)>=0.5*denom else None
    r['snow_days']=round(sum(1 for v in sn if v['SNOW']>=3)*365/len(sn),1) if len(sn)>=0.1*denom else None
    r['mixed_or_snow_precip_days']=round(sum(1 for v in both if v['PRCP']>=3 and v['SNOW']>=3)*365/len(both),1) if len(both)>=0.1*denom else None
    # Rain = full-period precip days minus estimated mixed/snow precip days.
    # Using only the both-elements subset for rain biases warm stations, where
    # SNOW reporting years are a nonrandom subset of 1991-2020.
    r['rain_days']=round(max(0.0,r['precip_days']-r['mixed_or_snow_precip_days']),1) if (r['precip_days'] is not None and r['mixed_or_snow_precip_days'] is not None) else None
    if r['rain_days'] is None or r['snow_days'] is None:
        print('low coverage',r['station'],'prcp',r['prcp_coverage'],'snow',r['snow_coverage'],'both',r['ghcn_coverage'])

for tier in ['small','mid','large']:
    a=sorted([r for r in rows if r['tier']==tier],key=lambda x:(x['cloudy'],-x['clear'],x['city']))
    for i,r in enumerate(a,1): r['rank_least_gray']=i
    print('\n',tier,len(a))
    for r in a[:12]: print(' least',r['rank_least_gray'],r['city'],r['state'],r['pop'],r['clear'],r['partly'],r['cloudy'],r['rain_days'],r['snow_days'],r['years'],r['ghcn_coverage'])
    for r in a[-12:]: print(' most',r['rank_least_gray'],r['city'],r['state'],r['pop'],r['clear'],r['partly'],r['cloudy'],r['rain_days'],r['snow_days'],r['years'],r['ghcn_coverage'])

rows_sorted=sorted(rows,key=lambda x:({'small':0,'mid':1,'large':2}[x['tier']],x['rank_least_gray']))
fields=['tier','rank_least_gray','city','state','place','pop','pop_source','station','wban','ghcn_id','cloud_record_years','blue_clear_days','partly_cloudy_days','overcast_cloudy_days','sky_total','rain_days_no_measurable_snow_1991_2020','snow_days_1991_2020','precip_days_1991_2020','ghcn_both_coverage_1991_2020','prcp_coverage_1991_2020','snow_coverage_1991_2020']
with open(base/'gray-sky-rankings.csv','w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
    for r in rows_sorted:
        w.writerow({'tier':r['tier'],'rank_least_gray':r['rank_least_gray'],'city':r['city'],'state':r['state'],'place':r['place'],'pop':r['pop'],'pop_source':r['pop_source'],'station':r['station'],'wban':r['wban'],'ghcn_id':r['ghcn_id'],'cloud_record_years':r['years'],'blue_clear_days':r['clear'],'partly_cloudy_days':r['partly'],'overcast_cloudy_days':r['cloudy'],'sky_total':r['clear']+r['partly']+r['cloudy'],'rain_days_no_measurable_snow_1991_2020':r['rain_days'],'snow_days_1991_2020':r['snow_days'],'precip_days_1991_2020':r['precip_days'],'ghcn_both_coverage_1991_2020':r.get('ghcn_coverage'),'prcp_coverage_1991_2020':r.get('prcp_coverage'),'snow_coverage_1991_2020':r.get('snow_coverage')})
(base/'rankings.json').write_text(json.dumps(rows_sorted,indent=2))
print('wrote',base/'gray-sky-rankings.csv')
