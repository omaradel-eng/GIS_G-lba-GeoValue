"""Gölbaşı • nested spatial model comparison. Run with Python 3.12."""
import os
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
from pathlib import Path
import json, sys, warnings
import numpy as np
import pandas as pd
import joblib
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupKFold
from sklearn.metrics import r2_score, mean_absolute_error, root_mean_squared_error
from lightgbm import LGBMRegressor
from xgboost import XGBRegressor
from concurrent.futures import ProcessPoolExecutor

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'results'
SEED=20261220
GEO='dist_road dist_school dist_hospital dist_park dist_transport dist_center ndvi ndbi mndwi ndbi_change viirs_ntl elevation slope wc_built wc_crop wc_tree dw_built_2026 dw_built_change'.split()
NUM=['alan_m2','kaks_emsal']+GEO
CAT=['imar_durumu','arsa_tipi','tapu_durumu','kimden','gabari']
FEATURES=NUM+CAT
TARGET='unit_tl_m2'
GRID={
 'Random Forest':[dict(n_estimators=180,max_features=f,min_samples_leaf=m) for f in (.4,.85) for m in (1,4)],
 'XGBoost':[dict(n_estimators=n,max_depth=d,learning_rate=.045,subsample=.85,colsample_bytree=.85,min_child_weight=4,reg_lambda=2) for n in (90,180) for d in (2,4)],
 'LightGBM':[dict(n_estimators=n,num_leaves=l,learning_rate=.045,min_child_samples=m,reg_lambda=2,verbosity=-1,deterministic=True,force_col_wise=True) for n in (90,180) for l,m in [(6,10),(12,6)]]
}
def build(name, params):
    prep=ColumnTransformer([('num',SimpleImputer(strategy='median',add_indicator=True),NUM),
        ('cat',make_pipeline(SimpleImputer(strategy='constant',fill_value='Missing'),
                                 OneHotEncoder(handle_unknown='ignore',sparse_output=False)),CAT)],
                                 verbose_feature_names_out=False).set_output(transform='pandas')
    cls={'Random Forest':RandomForestRegressor,'LightGBM':LGBMRegressor,'XGBoost':XGBRegressor}[name]
    return make_pipeline(prep,cls(random_state=SEED,n_jobs=1,**params))

def metrics(y,p):
    return {'R2':r2_score(y,p),'RMSE':root_mean_squared_error(y,p),'MAE':mean_absolute_error(y,p),
            'median_APE_pct':np.median(abs(y-p)/y)*100,'within15_pct':100*np.mean(abs(y-p)/y<=.15)}
def splits(d,n):
    for a,b in GroupKFold(n_splits=n).split(d,groups=d.block_5km):
        train,test=d.iloc[a],d.iloc[b]
        for key in ('site','block_5km'):
            assert set(train[key]).isdisjoint(test[key])
        yield train,test

def fit(d,name,params):
    return build(name,params).fit(d[FEATURES],d[TARGET])
def predict(model,d):
    return np.maximum(0,model.predict(d[FEATURES]))
def tune(data,name,fold):
    inner=list(splits(data,3))
    log=[]
    for i,p in enumerate(GRID[name]):
        errors=np.concatenate([predict(fit(a,name,p),b)-b[TARGET].to_numpy() for a,b in inner])
        log.append(dict(model=name,fold=fold,choice=i,inner_RMSE=float(np.sqrt(np.mean(errors**2))),parameters=json.dumps(p)))
    best=min(log,key=lambda x:x['inner_RMSE'])['choice']
    return fit(data,name,GRID[name][best]),best,log

def evaluate(args):
    name,fold,a,b=args
    model,i,log=tune(a,name,fold)
    pred=predict(model,b)
    rec=dict(model=name,fold=fold,n=len(b),blocks=b.block_5km.nunique(),choice=i,**metrics(b[TARGET],pred))
    return rec,log,b.index.to_numpy(),pred

def explain(model,d):
    import shap
    Z=model[0].transform(d[FEATURES])
    tree=model[-1]
    if isinstance(tree,LGBMRegressor):
        raw=tree.predict(Z,pred_contrib=True)
        phi,base=raw[:,:-1],raw[:,-1]
    elif isinstance(tree,XGBRegressor):
        import xgboost as xgb
        raw=tree.get_booster().predict(xgb.DMatrix(Z),pred_contribs=True)
        phi,base=raw[:,:-1],raw[:,-1]
    else:
        exp=shap.TreeExplainer(tree,feature_perturbation='tree_path_dependent')
        phi=exp.shap_values(Z)
        base=np.full(len(d),np.asarray(exp.expected_value).item())
    grouped=pd.DataFrame(0.,columns=FEATURES,index=d.index)
    for j,c in enumerate(Z.columns):
        key=c.replace('missingindicator_','')
        if key not in NUM: key=next(k for k in CAT if key.startswith(k+'_'))
        grouped[key]+=phi[:,j]
    assert np.allclose(grouped.sum(axis=1)+base,model.predict(d[FEATURES]),atol=.1,rtol=1e-5)
    grouped.insert(0,'base',base)
    return grouped

def run(path):
    OUT.mkdir(exist_ok=True)
    d=pd.read_csv(path,dtype={'gabari':str})
    assert d.fid.is_unique and d[TARGET].gt(0).all() and np.isfinite(d[GEO]).all().all()
    assert (d.block_5km==((d.x//5000).astype(int).astype(str)+'_'+(d.y//5000).astype(int).astype(str))).all()
    outer=list(splits(d,5))
    y=d[TARGET]
    oof=d[['fid','site','block_5km','review','latitude','longitude',TARGET]].copy()
    for f,(a,b) in enumerate(outer,1):
        oof.loc[b.index,'fold']=f
        oof.loc[b.index,'Training mean']=a[TARGET].mean()
    oof['fold']=oof.fold.astype(int)
    records=[]; tuning=[]
    jobs=[(name,i,a,b) for name in GRID for i,(a,b) in enumerate(outer,1)]
    with ProcessPoolExecutor(max_workers=min(5,os.cpu_count() or 1)) as pool:
        for rec,log,idx,p in pool.map(evaluate,jobs):
            print(rec,flush=True)
            oof.loc[idx,rec['model']]=p
            records.append(rec); tuning+=log
    scores=pd.DataFrame([dict(model=k,**metrics(y,oof[k])) for k in list(GRID)+['Training mean']]).sort_values('RMSE')
    print(scores.to_string(index=False),flush=True)
    winner=scores[scores.model!='Training mean'].model.iloc[0]
    scores.to_csv(OUT/'comparison.csv',index=False)
    pd.DataFrame(records).to_csv(OUT/'outer_folds.csv',index=False)
    oof['estimate']=oof[winner]
    oof['residual']=y-oof.estimate
    oof.to_csv(OUT/'predictions.csv',index=False)
    sv=[]
    for rec,(a,b) in zip([r for r in records if r['model']==winner],outer):
        model=fit(a,winner,GRID[winner][rec['choice']])
        assert np.allclose(predict(model,b),oof.loc[b.index,winner])
        sv.append(explain(model,b))
    sv=pd.concat(sv).sort_index()
    sv[FEATURES].abs().mean().sort_values(ascending=False).rename('mean_abs_SHAP_TL_m2').to_csv(OUT/'importance.csv',index_label='variable')
    sv.insert(0,'fid',d.fid)
    sv.to_csv(OUT/'shap.csv',index=False)
    model,choice,log=tune(d,winner,'full')
    pd.DataFrame(tuning+log).to_csv(OUT/'tuning.csv',index=False)
    joblib.dump(model,OUT/'winner.joblib',compress=3)
    assert np.allclose(predict(joblib.load(OUT/'winner.joblib'),d),predict(model,d))
    meta=dict(model=winner,parameters=GRID[winner][choice],features=FEATURES,n=len(d),sites=d.site.nunique(),blocks=d.block_5km.nunique(),seed=SEED,
              version='V3-ML1',date='2026-12-20',target=TARGET,nonnegative_floor=True)
    (OUT/'model.json').write_text(json.dumps(meta,indent=2))
    # Sensitivity checks use the same nested procedure and the selected family.
    scenarios=[]
    for key,t in [('10 km',d.copy()),('5 km without approximate sites',d[d.review.isna()].copy())]:
        if key=='10 km':t['block_5km']=(t.x//10000).astype(int).astype(str)+'_'+(t.y//10000).astype(int).astype(str)
        pp=pd.Series(index=t.index,dtype=float)
        for f,(a,b) in enumerate(splits(t,5)):
            pp.loc[b.index]=predict(tune(a,winner,f)[0],b)
        scenarios.append(dict(test=key,n=len(t),blocks=t.block_5km.nunique(),**metrics(t[TARGET],pp)))
        pd.DataFrame(scenarios).to_csv(OUT/'sensitivity.csv',index=False)
    print('Complete',winner,flush=True)
if __name__=='__main__': run(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'regression_dataset.csv')
