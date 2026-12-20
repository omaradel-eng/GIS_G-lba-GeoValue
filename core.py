"""Local spatial inference and XGBoost refitting, using only packaged data."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import json,sqlite3,datetime,functools
import numpy as np,pandas as pd
from sklearn.model_selection import GroupKFold
from sklearn.metrics import r2_score,root_mean_squared_error
from pyproj import Transformer
import shapely as sh
D=Path(__file__).resolve().parent/'data'
transform=Transformer.from_crs(4326,32636,always_xy=True)
inverse=Transformer.from_crs(32636,4326,always_xy=True)
# V1.1. The browser already has the fitted trees in web/snapshot.js.
# The server only needs a fresh pipeline for retraining uploaded data.
# Never deserialize a platform-specific XGBoost training snapshot here.
geo = (
    "dist_road dist_school dist_hospital dist_park dist_transport dist_center "
    "ndvi ndbi mndwi ndbi_change viirs_ntl elevation slope wc_built wc_crop "
    "wc_tree dw_built_2026 dw_built_change"
).split()
num = ["alan_m2", "kaks_emsal"] + geo
cat = ["imar_durumu", "arsa_tipi", "tapu_durumu", "kimden", "gabari"]
cols = num + cat

def fresh_pipeline(n, depth):
    """Rebuild the original V3 preprocessing and XGBoost configuration."""
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder
    from xgboost import XGBRegressor

    prep = ColumnTransformer([
        ("num", SimpleImputer(strategy="median", add_indicator=True), num),
        ("cat", make_pipeline(
            SimpleImputer(strategy="constant", fill_value="Missing"),
            OneHotEncoder(handle_unknown="ignore", sparse_output=False)
        ), cat)
    ], verbose_feature_names_out=False).set_output(transform="pandas")
    regressor = XGBRegressor(
        n_estimators=n, max_depth=depth, learning_rate=0.045,
        subsample=0.85, colsample_bytree=0.85, min_child_weight=4,
        reg_lambda=2, random_state=20261220, n_jobs=1
    )
    return make_pipeline(prep, regressor)

field='unit_tl_m2'
scenario=dict(alan_m2=1000,imar_durumu='Tarla',arsa_tipi=np.nan,tapu_durumu='Müstakil Tapulu',kimden='Emlak Ofisinden',kaks_emsal=np.nan,gabari=np.nan)
grid=pd.concat([pd.read_csv(D/'grid.csv'),pd.read_csv(D/'grid_features.csv')],axis=1).assign(**scenario)
def records(df):return json.loads(df.to_json(orient='records',force_ascii=False,double_precision=15))
def portable(m):
    # Export the fitted transforms and exact split values so the HTML viewer also works offline.
    b=m[-1].get_booster()
    base=json.loads(b.save_config())['learner']['learner_model_param']['base_score']
    names=list(m[0].get_feature_names_out())
    def encode(n):
        if 'leaf' in n:return n['leaf']
        branches={c['nodeid']:c for c in n['children']}
        return [names.index(n['split']),n['split_condition'],encode(branches[n['yes']]),encode(branches[n['no']])]
    return dict(base=float(base.strip('[]')),names=names,med=float(m[0].transformers_[0][1].statistics_[1]),trees=[encode(json.loads(t)) for t in b.get_dump(dump_format='json')])
def snapshot(m,d,version,date,stats):
    raw=m.predict(grid[cols])
    estimates=np.maximum(0,raw)
    ref=float(np.median(estimates))
    if ref<=0:raise ValueError('The grid median is not positive. Check the input prices.')
    listing=records(d[['name','latitude','longitude','x','y',field,'estimate','flag']+cols])
    return dict(rows=listing,prices=estimates.tolist(),median=ref,tree=portable(m),stats=stats,version=version,date=date)
@functools.lru_cache(maxsize=1)
def stack():
    result=[]
    for name in geo[6:]:
        cache=D/(name+".npy")
        if cache.exists():
            result.append(np.load(cache,mmap_mode="r",allow_pickle=False))
            continue
        with np.load(D/(name+'.npz')) as z:
            r=z['delta'].transpose(1,2,0).copy().view('uint32')[:,:,0]
            result.append(np.cumsum(r,axis=1,dtype=np.uint32).view('float32'))
    return result
@functools.lru_cache(maxsize=1)
def vectors():
    tables=[['main_roads'],['schools_point','schools_polygon'],['hospitals_point','hospitals_polygon'],['parks_point','parks_polygon'],['transport_point']]
    def wkb(b):return b[8+[0,32,48,48,64][(b[3]>>1)&7]:]
    features=[]
    with sqlite3.connect((D/'osm_access.gpkg').as_uri()+'?mode=ro',uri=True) as db:
        for tabs in tables:
            gs=sh.from_wkb([wkb(r[0]) for table in tabs for r in db.execute('SELECT geom FROM '+table)])
            features.append((gs,sh.STRtree(gs)))
    return features
def local(x,y):
    # The entire 250 m neighbourhood must be inside the retained raster.
    if not (461800<=x<=506390 and 4349740<=y<=4417820):raise ValueError('Outside local raster coverage.')
    i=int((4418070-y)//30);j=int((x-461550)//30)
    u=np.arange(max(0,i-9),min(2286,i+10));v=np.arange(max(0,j-9),min(1503,j+10))
    mask=np.hypot(461565+30*v-x,(4418055-30*u-y)[:,None])<=250
    p=sh.Point(x,y)
    vals=[round(p.distance(gs[t.nearest(p)]),2) for gs,t in vectors()]
    vals.append(round(float(np.hypot(*(np.array(transform.transform(32.8541,39.9208))-[x,y]))),2))
    for raster in stack():
        a=raster[np.ix_(u,v)][mask]
        if not len(a) or not np.isfinite(a).all() or np.any(a==-9999):raise ValueError('Incomplete 250 m raster coverage.')
        vals.append(float(a.mean(dtype=np.float64)))
    latlon=inverse.transform(x,y)
    return dict(zip(geo,vals),longitude=latlon[0],latitude=latlon[1],x=x,y=y)
def data():
    return pd.read_csv(D/'training.csv',dtype={'gabari':str})
def fit_new(d):
    """Use the same nested spatial selection as the study for the XGBoost family."""
    groups=(d.x//5000).astype(int).astype(str)+'_'+(d.y//5000).astype(int).astype(str)
    def parts(idx,k):
        for a,b in GroupKFold(k).split(idx,groups=groups.iloc[idx]):yield idx[a],idx[b]
    X=d[cols];y=d[field].to_numpy();idx=np.arange(len(y));oof=np.zeros(len(y))
    def tune(train):
        trials=[]
        for n in [90,180]:
            for depth in [2,4]:
                pipeline=fresh_pipeline(n, depth)
                loss=0.
                for a,b in parts(train,3):
                    pipeline.fit(X.iloc[a],y[a])
                    loss+=np.square(y[b]-np.maximum(pipeline.predict(X.iloc[b]),0)).sum()
                trials.append((loss,pipeline))
        return min(trials,key=lambda v:v[0])[1].fit(X.iloc[train],y[train])
    for a,b in parts(idx,5):oof[b]=np.maximum(0,tune(a).predict(X.iloc[b]))
    d['estimate']=oof
    return tune(idx),dict(r2=r2_score(y,oof),rmse=root_mean_squared_error(y,oof),medape=float(np.median(abs(oof/y-1))*100))
