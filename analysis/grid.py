"""Build a local, fixed-parcel scenario from the V3 vectors and V2 numerical stack."""
from train import ROOT,OUT,pd,np,joblib,predict,GEO
from pathlib import Path
import rasterio,shapely as sh,sqlite3,sys,json
from pyproj import Transformer
from scipy.spatial import cKDTree
from rasterio.transform import from_origin
from shapely import STRtree
STEP=300
UP=Transformer.from_crs(4326,32636,always_xy=True)
DOWN=Transformer.from_crs(32636,4326,always_xy=True)
GROUPS={'road':['main_roads'],'school':['schools_point','schools_polygon'],'hospital':['hospitals_point','hospitals_polygon'],'park':['parks_point','parks_polygon'],'transport':['transport_point']}
def vectors(path):
    def wkb(b):
        assert b[:2]==b'GP'
        return b[8+[0,32,48,48,64][(b[3]>>1)&7]:]
    with sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True) as db:
        for name,tables in GROUPS.items():
            bs=[]
            for table in tables:
                assert db.execute('SELECT srs_id FROM gpkg_geometry_columns WHERE table_name=?',(table,)).fetchone()[0]==32636
                bs.extend(wkb(b[0]) for b in db.execute('SELECT geom FROM '+table))
            yield name,sh.from_wkb(bs)
def access(x,y,path):
    pts=sh.points(x,y)
    result={}
    for name,geoms in vectors(path):
        result['dist_'+name]=sh.distance(pts,geoms[STRtree(geoms).nearest(pts)]).round(2)
    x0,y0=UP.transform(32.8541,39.9208)
    result['dist_center']=np.hypot(x-x0,y-y0).round(2)
    return pd.DataFrame(result)
def grid(stack,osm,datafile):
    data=pd.read_csv(datafile,dtype={'gabari':str})
    model=joblib.load(OUT/'winner.joblib')
    with rasterio.open(stack) as src:
        assert src.crs.to_epsg()==32636 and src.res==(30,30) and list(src.descriptions)==GEO[6:]
        x0,y0=src.bounds.left,src.bounds.top
        nx,ny=src.width//10,src.height//10
        iy,ix=np.indices((ny,nx)); ix=ix.ravel(); iy=iy.ravel()
        x=x0+(ix+.5)*STEP; y=y0-(iy+.5)*STEP
        # Cell-centre sample offsets relative to the grid centre between four 30 m pixels.
        v,u=np.mgrid[-9:9,-9:9]; mask=np.hypot(u+.5,v+.5)*30<=250
        rr=iy[:,None]*10+5+v[mask]; cc=ix[:,None]*10+5+u[mask]
        eligible=(rr.min(1)>=0)&(rr.max(1)<src.height)&(cc.min(1)>=0)&(cc.max(1)<src.width)
        rr=rr.clip(0,src.height-1); cc=cc.clip(0,src.width-1)
        cols={}
        for j,name in enumerate(src.descriptions,1):
            values=src.read(j)[rr,cc]
            valid=np.isfinite(values)&(values!=src.nodata)
            eligible &= valid.all(axis=1)
            cols[name]=values.mean(axis=1,dtype=np.float64)
    x=x[eligible];y=y[eligible]
    df=pd.DataFrame(cols)[eligible].reset_index(drop=True)
    acc=access(np.r_[x,data.x],np.r_[y,data.y],osm)
    assert np.max(np.abs(acc.iloc[len(x):].values-data[list(acc)].values))<.011
    df=pd.concat([df,acc.iloc[:len(x)]],axis=1)
    scenario=dict(alan_m2=1000,imar_durumu='Tarla',arsa_tipi=None,tapu_durumu='Müstakil Tapulu',kimden='Emlak Ofisinden',kaks_emsal=None,gabari=None)
    for name,value in scenario.items(): df[name]=value if value is not None else np.nan
    estimates=predict(model,df)
    nearest=cKDTree(data[['x','y']].values).query(np.c_[x,y])[0]
    hull=sh.convex_hull(sh.multipoints(data[['x','y']].values))
    supported=sh.contains_xy(hull,x,y)&(nearest<=5000)
    ref=float(np.median(estimates[supported]))
    print('valid, supported, median, price range',len(x),supported.sum(),ref,estimates.min(),estimates.max())
    cols=['price_tl_m2','index_median_100','nearest_sample_m','support_flag']
    with rasterio.open(OUT/'valuation_300m.tif','w',driver='GTiff',width=nx,height=ny,count=4,dtype='float32',
            nodata=-9999,compress='deflate',crs='EPSG:32636',transform=from_origin(x0,y0,STEP,STEP)) as dst:
        for i,(name,z) in enumerate(zip(cols,[np.where(supported,estimates,-9999),np.where(supported,estimates/ref*100,-9999),nearest,supported]),1):
            out=np.full((ny,nx),-9999,dtype='float32')
            out.flat[np.flatnonzero(eligible)]=z
            dst.write(out,i);dst.set_band_description(i,name)
    lon,lat=DOWN.transform(x,y)
    pd.DataFrame(dict(longitude=lon,latitude=lat,x=x,y=y,price_tl_m2=estimates,index_median_100=estimates*100/ref,
                      nearest_sample_m=nearest))[supported].to_csv(OUT/'grid.csv',index=False,float_format='%.7f')
    df[supported][GEO].to_csv(OUT/'grid_features.csv',index=False)
    (OUT/'scenario.json').write_text(json.dumps(dict(scenario=scenario,median=ref,step=STEP,cells=int(supported.sum()),
           support='Inside the sample convex hull, at most 5 km from a listing, with complete 250 m raster windows.'),ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__': grid(sys.argv[1],sys.argv[2],sys.argv[3] if len(sys.argv)>3 else ROOT/'regression_dataset.csv')
