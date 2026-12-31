import re, pathlib, json
p=pathlib.Path.home()/'workspace/gray-sky-cities/data/clpcdy23.txt'
rows=[]
for line in p.read_text(errors='ignore').splitlines():
    m=re.match(r'^(\d{5})(.+?)\s{2,}(\d+)\s+(.*)$',line)
    if not m: continue
    wban,name,yrs,rest=m.groups()
    nums=[0 if x=='*' else int(x) for x in rest.split()]
    if len(nums)!=39:
        print('bad',line,len(nums)); continue
    rows.append(dict(wban=wban,name=name.strip(),years=int(yrs),clear=nums[-3],partly=nums[-2],cloudy=nums[-1],monthly=nums[:-3]))
print(len(rows))
print(rows[:3])
print('sum range',min(r['clear']+r['partly']+r['cloudy'] for r in rows),max(r['clear']+r['partly']+r['cloudy'] for r in rows))
pathlib.Path.home().joinpath('workspace/gray-sky-cities/data/ccd.json').write_text(json.dumps(rows,indent=2))
for r in sorted(rows,key=lambda x:x['cloudy']):
    print(r['cloudy'],r['name'],r['years'])
