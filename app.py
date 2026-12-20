"""Run from this folder using python app.py. Each fit is isolated to the requesting tab."""
from core import *
from fastapi import FastAPI,Request,HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.concurrency import run_in_threadpool
import math,csv,io,threading,hashlib
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
lock=threading.Lock()
original=data()
bounds=sh.convex_hull(sh.multipoints(original[['x','y']].values))
def supported(x,y):
    return bool(sh.covers(bounds,sh.Point(x,y)) and np.hypot(original.x-x,original.y-y).min()<=5000)
@app.get("/health")
def health():
    return {"status":"ok","listings":len(original)}

@app.get('/api/point')
def point(x:float,y:float):
    if not (math.isfinite(x) and math.isfinite(y) and supported(x,y)):raise HTTPException(422,'Outside the study footprint. Select a coloured cell.')
    try:return local(x,y)
    except ValueError as e:raise HTTPException(422,str(e))

def validate(raw):
    s=raw.decode('utf-8-sig').strip()
    if s.startswith('{'):
        obj=json.loads(s)
        if obj.get('type')!='FeatureCollection':raise ValueError('Expected a GeoJSON FeatureCollection.')
        rows=[]
        for feature in obj['features']:
            if feature['geometry']['type']!='Point':raise ValueError('Only Point geometries are supported.')
            a,b=feature['geometry']['coordinates'][:2]
            rows.append(dict(feature['properties'],longitude=a,latitude=b))
    else:
        reader=csv.DictReader(io.StringIO(s))
        if reader.fieldnames and len(set(reader.fieldnames))!=len(reader.fieldnames):raise ValueError('Duplicate CSV header.')
        rows=list(reader)
    if not 1<=len(rows)<=300:raise ValueError('Provide 1 to 300 rows, UTF-8 with comma separators or GeoJSON.')
    result=[]; seen=set()
    def key(r):return tuple(round(float(r[k]),5) for k in ['latitude','longitude','alan_m2',field])
    seen.update(key(r) for r in records(original))
    for i,row in enumerate(rows,1):
        def err(msg):raise ValueError(f'Row {i} — {msg}')
        extra=set(row)-set(['longitude','latitude',field]+cols)
        if extra:err('Unsupported columns. Use the template and remove '+', '.join(map(str,extra)))
        def number(k,lo,hi):
            try:v=float(row[k])
            except (ValueError,KeyError,TypeError):err('Missing or invalid '+k)
            if not math.isfinite(v) or not lo<=v<=hi:err(f'{k} must be between {lo} and {hi}')
            return v
        lon=number('longitude',32,34);lat=number('latitude',39,40)
        x,y=transform.transform(lon,lat)
        if not supported(x,y):err('Coordinates outside the study footprint.')
        r=local(x,y)
        r.update(name='New listing',flag=False,alan_m2=number('alan_m2',1,1e8),unit_tl_m2=number(field,.01,1e7),kaks_emsal=np.nan)
        if row.get('kaks_emsal') not in ('',None):r['kaks_emsal']=number('kaks_emsal',0,20)
        for k in cat:
            val=str(row.get(k) or '').strip()
            if val and val not in original[k].dropna().unique():err('Unknown '+k+'. See the allowed values file.')
            r[k]=val or np.nan
        for k in geo:
            if row.get(k) not in ('',None):
                lo,hi=((-2,2) if 'change' in k else (-1,1))
                if k.startswith('dist_'):lo,hi=0,200000
                if k in ('wc_built','wc_crop','wc_tree','dw_built_2026'):lo,hi=0,1
                if k=='elevation':lo,hi=-500,9000
                if k=='slope':lo,hi=0,90
                if k=='viirs_ntl':lo,hi=-100,10000
                r[k]=number(k,lo,hi)
        if key(r) in seen:err('Duplicate location, area and asking price.')
        seen.add(key(r));result.append(r)
    return pd.DataFrame(result)
def handle(raw,fit):
    if not lock.acquire(False):raise HTTPException(429,'Another update is running. Try again shortly.')
    try:
        try:new=validate(raw)
        except (ValueError,KeyError,AttributeError,TypeError,IndexError,csv.Error,OverflowError,RecursionError) as e:raise HTTPException(422,str(e)[:240])
        if not fit:return {'count':len(new)}
        d=pd.concat([original,new],ignore_index=True)
        m,stats=fit_new(d)
        now=datetime.datetime.now(datetime.timezone.utc)
        return snapshot(m,d,'V3-'+hashlib.sha256(raw).hexdigest()[:7],now.strftime('%Y-%m-%d %H:%M UTC'),stats)
    finally:lock.release()
@app.post('/api/import')
async def update(request:Request,fit:bool=False):
    if request.headers.get('x-study')!='golbasi':raise HTTPException(400,'Use the Model lab form.')
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>1500000:raise HTTPException(413,'Maximum file size is 1.5 MB.')
    return await run_in_threadpool(handle,bytes(raw),fit)
app.mount('/',StaticFiles(directory=D.parent/'web',html=True),name='viewer')
if __name__=='__main__':
    import uvicorn,webbrowser
    threading.Timer(2,lambda:webbrowser.open('http://127.0.0.1:8000')).start()
    uvicorn.run(app,host='127.0.0.1',port=8000)
