"""Compute global and local Moran statistics on de-identified observations."""
import csv, json, math
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parent
with (P/'regression_dataset.csv').open(encoding='utf8') as f:
    data=list(csv.DictReader(f))
groups={}
for r in data:
    for col in ('x','y','latitude','longitude','unit_tl_m2'):r[col]=float(r[col])
    r['site']=int(r['site'])
    groups.setdefault((r['x'],r['y']),[]).append(r)
def savecsv(name,rows):
    with (P/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
sites=list(groups.values())
assert len(sites)==325
X=np.array(list(groups)); Y=np.array([np.median([r['unit_tl_m2'] for r in rs]) for rs in sites])
def weights(x,k):
    ds=((x[:,None,:]-x[None,:,:])**2).sum(axis=2)
    np.fill_diagonal(ds,np.inf)
    return ds.argsort(axis=1,kind='stable')[:,:k]
B=9999
SEED=20261220
def global_test(x,y,k,label):
    ix=weights(x,k); z=y-y.mean()
    # Each row of the weights matrix sums to one.
    def calc(u):
        return (u*u[...,ix].mean(axis=-1)).sum(axis=-1)/np.dot(z,z)
    obs=calc(z)
    rng=np.random.default_rng(SEED)
    sims=np.concatenate([calc(rng.permuted(np.tile(z,(min(100,B-start),1)),axis=1)) for start in range(0,B,100)])
    null=-1/(len(y)-1)
    p=(1+np.count_nonzero(np.abs(sims-null)>=abs(obs-null)))/(B+1)
    return {'case':label,'n':len(y),'k':k,'I':float(obs),'expected':null,'p_two_sided':float(p),'permutations':B}
keep=np.array([not rs[0]['review'] for rs in sites])
tests=[global_test(X,Y,k,'distinct locations') for k in [8,4,12]]
tests.append(global_test(X[keep],Y[keep],8,'exclude two approximate points'))
tests.append(global_test(X,np.log(Y),8,'log unit price'))
tests.append(global_test(np.array([[r['x'],r['y']] for r in data]),np.array([r['unit_tl_m2'] for r in data]),8,'all ads including repeated point'))
savecsv('global_moran.csv',tests)
k=8
ix=weights(X,k)
n=len(Y)
z=(Y-Y.mean())/Y.std(ddof=1)
lag=z[ix].mean(axis=1)
I=z*lag
assert math.isclose(I.sum()/(n-1),tests[0]['I'])
# Conditional local randomisation, sampling without replacement within each draw.
# All sites have the same k and equal weights. Reuse a uniform rank sample.
rng=np.random.default_rng(SEED+1)
samp=np.stack([rng.choice(n-1,k,replace=False) for _ in range(B)])
p=[]
for i in range(n):
    sim=z[i]*np.delete(z,i)[samp].mean(axis=1)
    null=-z[i]**2/(n-1)
    p.append((1+np.count_nonzero(abs(sim-null)>=abs(I[i]-null)-1e-13))/(B+1))
p=np.array(p)
order=np.argsort(p)
q=np.empty(n)
q[order]=np.minimum(1,np.minimum.accumulate((p[order]*n/np.arange(1,n+1))[::-1])[::-1])
records=[]; geo=[]
for i,rs in enumerate(sites):
    r=rs[0]
    quadrant=('H' if z[i]>0 else 'L')+('H' if lag[i]>0 else 'L')
    out={'site':r['site'],'n_ads':len(rs),'price_m2':float(Y[i]),'neigh_mean':float(Y[ix[i]].mean()),'local_i':float(I[i]),'p_local':float(p[i]),'q_bh':float(q[i]),'lisa':quadrant if q[i]<=.05 else 'NS','raw_lisa':quadrant if p[i]<=.05 else 'NS','review':r['review'],'near8_m':float(np.linalg.norm(X[i]-X[ix[i,-1]]))}
    geo.append({'type':'Feature','geometry':{'type':'Point','coordinates':[r['longitude'],r['latitude']]},'properties':out})
    records.append(dict(out,fids='|'.join(str(h['fid']) for h in rs),easting=r['x'],northing=r['y']))
savecsv('local_moran.csv',records)
(P/'Golbasi_LISA.geojson').write_text(json.dumps({'type':'FeatureCollection','name':'Golbasi_LISA','features':geo},allow_nan=False),encoding='utf8')
print(tests)
from collections import Counter
print('Price mean/median',Y.mean(),np.median(Y),'blocks',len(set(r['block_5km'] for r in data)))
for c in ['lisa','raw_lisa']:
    print(c,Counter(r[c] for r in records))
