import json, glob, os, csv
base='/home/claude/adrianapsay/text-to-spaceship/v6/data/designs/'
out=[]
def sig(path):
    if not os.path.exists(path): return None
    d=json.load(open(path))
    v=((d.get('variant') or {}).get('variant')) or {}
    row=((d.get('compare') or {}).get('rows') or [{}])[0]
    parts=sorted((r['slot'],r['id'],r['qty']) for r in d.get('parts',[]))
    pl=v.get('placements') or []
    place=json.dumps(pl,sort_keys=True,default=lambda o:str(o))
    import hashlib
    return {'parts':hashlib.md5(json.dumps(parts).encode()).hexdigest()[:8],'n_parts':len(parts),'winner':row.get('variant_id'),'certified':row.get('certified'),'fill_pct':row.get('fill_pct'),'com_mm':row.get('com_offset_mm'),'placements':hashlib.md5(place.encode()).hexdigest()[:8],'layout':(d.get('layout') or {}).get('status') if isinstance(d.get('layout'),dict) else 'packed'}
names=sorted(set(os.path.basename(os.path.dirname(p))[5:] if os.path.basename(os.path.dirname(p)).startswith('det3-') else None for p in glob.glob(base+'det3-*/design.json'))-{None})
for n in names:
    a=sig(base+'det3-%s/design.json'%n); b=sig(base+'det11-%s/design.json'%n); s=sig(base+'%s/design.json'%n)
    row={'design':n}
    for k in ('parts','winner','certified','fill_pct','com_mm','placements','layout'):
        row[k+'_seed3']=a and a[k]; row[k+'_seed11']=b and b[k]; row[k+'_saved']=s and s[k]
    row['parts_same']= bool(a and b and a['parts']==b['parts']); row['parts_same_as_saved']=bool(a and s and a['parts']==s['parts'])
    row['layout_same']= bool(a and b and a['winner']==b['winner'] and a['placements']==b['placements'])
    row['layout_same_as_saved']=bool(a and s and a['winner']==s['winner'] and a['placements']==s['placements'])
    out.append(row)
    print(n.ljust(20),'parts',row['parts_same'],row['parts_same_as_saved'],'| layout',row['layout_same'],row['layout_same_as_saved'],'|',a and (a['winner'],a['fill_pct'],a['com_mm']), b and (b['winner'],b['fill_pct'],b['com_mm']), s and (s['winner'],s['fill_pct'],s['com_mm']))
os.makedirs('/home/claude/adrianapsay/text-to-spaceship/v6/experiments/2026-12-19/determinism',exist_ok=True)
w=csv.DictWriter(open('/home/claude/adrianapsay/text-to-spaceship/v6/experiments/2026-12-19/determinism/determinism.csv','w',newline=''),fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
