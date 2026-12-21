# GIS_Gölbaşı GeoValue
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25463821.svg)](https://doi.org/10.5281/zenodo.25463821)

CME434 Coğrafi Bilgi Sistemleri, Karabük Üniversitesi

**Team**  
OMAR ADEL OMAR AL-KHADER  
HACHIM SALEH ABAKAR

**Danışman: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab**

**Live application** — [Open Website](https://gis-g-lba-geovalue.onrender.com/)

**Zenodo** — [DOI: 10.5281/zenodo.25463821](https://doi.org/10.5281/zenodo.25463821)

## Exploring land asking prices in Gölbaşı, Ankara

The app compares asking prices for 326 listings at 325 locations. Select a listing or a map location, try a different area, zoning or park distance, and export the results. The 300 m map represents a 1,000 m² Tarla scenario at 15,201 supported cell centres within the sample hull and 5 km of a listing. A price index of 100 represents the grid median. Estimates are indicative only and cannot replace a licensed appraisal.

## Results

The model uses seven listing features, six distances and twelve environmental features. Five outer folds use 5 km spatial blocks, with three inner folds for tuning. XGBoost achieved pooled R² 0.594 and RMSE 8,397 TL/m². Median absolute percentage error was 49.5%. Performance falls to R² 0.320 on 10 km blocks. Two sites have approximate coordinates. Listing estimates use held-out predictions. New scenarios use the full model.

## Run the application

Use Python 3.12. Install dependencies with `python -m pip install -r requirements.txt`. Run `python -m uvicorn app:app --port 8000` to start the local server and open http://127.0.0.1:8000. For Render use a Docker Web Service from the repository root. The Dockerfile prepares memory-mapped rasters and starts the API on the assigned port. The health endpoint is `/health`.

In Model lab, download the template, enter WGS 84 point coordinates, area and TL/m² asking price, validate, then retrain. Supply only data suitable for transfer to the server. Updates are temporary. Export results before refreshing. The server calculates spatial features from bundled layers without calls to external APIs.

## Reproduce the analysis

Install the analysis dependencies in a separate Python 3.12 environment using `python -m pip install -r analysis/requirements.txt`. Run from the repository root.

1. `python analysis/analyse.py` computes global Moran's I and LISA using eight neighbours, 9,999 permutations and a multiple-testing correction.
2. `python analysis/train.py` tunes Random Forest, LightGBM and XGBoost, fits the winning model and calculates SHAP values.
3. `python analysis/map.py` rebuilds the numerical stack from the bundled rasters and generates the grid from your newly trained model.

The analysis directory includes the de-identified regression table, model comparison, sensitivity tests and map. The web snapshot contains the fitted tree parameters. The public data include point coordinates, prices and model attributes. Original ads, source listing numbers and listing links are excluded.

## Sources

Team listing survey, December 2026. © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Contains modified Copernicus Sentinel data (2026). The satellite layer is a 10 m RGB median of 30 images from 16 September to 25 November 2026. See [Earth Engine sources](web/earth_engine_sources.csv) for Sentinel-2, VIIRS, SRTM, WorldCover and Dynamic World dates and methods. Analysis uses WGS 84 / UTM zone 36N (EPSG:32636).
