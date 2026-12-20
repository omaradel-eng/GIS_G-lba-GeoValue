"""Rebuild the analysis raster and grid after running train.py."""
from grid import grid, ROOT, OUT, GEO, np, rasterio, from_origin
from tempfile import TemporaryDirectory
from pathlib import Path
data=ROOT.parent/'data'
with TemporaryDirectory() as tmp:
    stack=Path(tmp)/'stack.tif'
    with rasterio.open(stack,'w',driver='GTiff',width=1503,height=2286,count=12,dtype='float32',
                       crs='EPSG:32636',transform=from_origin(461550,4418070,30,30),nodata=-9999) as dst:
        for i,band in enumerate(GEO[6:],1):
            with np.load(data/(band+'.npz')) as z:
                delta=z['delta'].transpose(1,2,0).copy().view('uint32')[:,:,0]
                dst.write(np.cumsum(delta,axis=1,dtype=np.uint32).view('float32'),i)
                dst.set_band_description(i,band)
    grid(stack,data/'osm_access.gpkg',ROOT/'regression_dataset.csv')
