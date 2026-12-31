"""Every number of the paper that comes from the stored results, computed afresh from the released csv files."""
import csv, collections, sys, os
R=sys.argv[1]; L=lambda f:list(csv.DictReader(open(os.path.join(R,f)))); bad=('changed','lost'); C=collections.Counter
F=L('facts.csv')
print('-- suite'); 
b=lambda v,p,f:[x for x in F if x['version']==v and x['profile']==p and x['format']==f and x['route']=='Blender to file' and x['file']!='unresolved']
for p in('default','fixed','full'): print(p,[(sum(x['file']=='preserved' for x in b('5.2.6',p,f)),len(b('5.2.6',p,f))) for f in('gltf','usd')])
cases=collections.defaultdict(dict)
for x in F:
    if x['route'].startswith('reference') and x['version']!='5.3.1': cases[x['case'],x['format']].setdefault(x['route'],[]).append(x['back'])
ok=C(tuple(all(v=='preserved' for v in cases[k][r]) for r in('reference to Blender','reference to Adobe')) for k in cases); print('hand files (Blender ok, Adobe ok)',len(cases),ok,[k for k in cases if all(any(v in bad for v in cases[k][r]) for r in cases[k])])
print('scenes built in Blender',len({x['case'] for x in F if x['route']=='Blender to file'}))
print('-- trips'); 
for a in('Adobe plugins','Blender 5.2.6'):
    for s in sorted({x['start'] for x in L('return_trips.csv') if x['application']==a}):
        t=[x for x in L('return_trips.csv') if x['application']==a and x['start']==s and 'unresolved' not in(x['middle'],x['back'])]
        print(a,s,len(t),C(('mid ok' if x['middle']=='preserved' else 'mid wrong','end ok' if x['back']=='preserved' else 'end wrong') for x in t),[x['case'] for x in t if x['middle'] in bad and x['back']=='preserved'])
print('-- public'); X=L('real_facts.csv')
sk=[x for x in X if x['route']=='all']; J={(x['id'],x['kind']) for x in X}; print('files',len(J),'not judged',len({(x['id'],x['kind']) for x in sk}),C('faces' if x['detail'].endswith('faces') and x['detail']!='0 faces' else x['detail'][:50] for x in sk))
d=collections.defaultdict(list); glass=set()
for x in X:
    if x['aspect'].startswith('preview surface alone'):       # glass kept in OpenPBR alone: reported apart, no loss
        if x['status'] in bad: glass.add((x['id'],x['route']))
        continue
    if x['route'] not in('all','info') and x['status'] in('preserved','changed','lost'): d[x['route'],x['group'],x['kind'],x['id']].append((x['aspect'],x['status']))
t=collections.defaultdict(lambda:[0,0]); asp=collections.defaultdict(set)
for (r,g,k,i),v in d.items():
    t[r,g,k][1]+=1; w=[a for a,s in v if s in bad]; t[r,g,k][0]+=bool(w)
    for a in w: asp[r,g,k,a].add(i)
for k in sorted(t): print(k,t[k])
for k in sorted(asp):
    if 'back' not in k[0]: print('   ',k,len(asp[k]))
print('glass in OpenPBR alone, files',C(r for _,r in glass)); print('refused',C((x['route'],x['group'],x['kind']) for x in X if x['status']=='refused'))
print('real trips',C((x['application'],x['kind'],x['middle'],x['end']) for x in L('real_trips.csv')))
O=L('options.csv'); print('options',{(f,o):sum(bool(x['still_affected']) for x in O if x['format']==f and x['options']==o) for f in('gltf','usd') for o in sorted({x['options'] for x in O if x['format']==f})})
m=collections.defaultdict(dict)
for x in L('causes_public.csv'): m[x['id']][x['file']]=x
print('causes public',len(m),C(v['as published']['messages']!='0' and bool(v['as published']['messages']) for v in m.values()),C((v['MaterialX removed']['material_picture'][:9],v['MaterialX removed']['texture_placement'][:9],v['MaterialX removed']['exit_code']) for v in m.values()))
V=L('validators_public.csv'); print('sources',sum(x['file']=='source' for x in V),'errors',sum(int(x['errors']) for x in V if x['file']=='source'))
