"""Decode the raster bands at build time for memory-mapped access."""
from pathlib import Path
import numpy as np
for path in sorted((Path(__file__).parent/'data').glob('*.npz')):
    with np.load(path) as archive:
        delta=archive['delta'].transpose(1,2,0).copy().view('uint32')[:,:,0]
        pixels=np.cumsum(delta,axis=1,dtype=np.uint32).view('float32')
        assert pixels.shape==(2286,1503)
        np.save(path.with_suffix('.npy'),pixels,allow_pickle=False)
