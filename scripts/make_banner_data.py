"""Build assets/data/region.json, the wind and temperature fields in the homepage banner.

Forecast frames     ECMWF AIFS (machine-learned global model, 0.25 deg), from Open-Meteo,
                    daily at 18 UTC (late morning in Boulder).
Projection frames   CMIP6 multi-model mean of decadal annual-mean warming under SSP2-4.5,
                    drawn over the ERA5 1990-2019 mean wind.

Every frame stores 2 m temperature as a departure from the 1990-2019 mean, so weather and
climate share one color scale:
  forecast    AIFS minus the ERA5 climatology for the same grid point, day of year and hour
  projection  each model's decade minus the same model's own 1990-2019 mean
(ERA5 climatology: WeatherBench 2. Projections: Pangeo CMIP6 archive on Google Cloud.)

Usage:  pip install -r scripts/requirements.txt
        python scripts/make_banner_data.py            # refresh everything
        python scripts/make_banner_data.py --forecast # new forecast, keep the projections
The deploy workflow runs the second form every day.
"""
from __future__ import annotations

import argparse
import base64
import http.client
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

OUT = Path(__file__).resolve().parents[1] / "assets" / "data" / "region.json"
LATS = np.arange(43.0, 36.9, -0.25)       # north to south
LONS = np.arange(-113.0, -96.9, 0.25)
T_SCALE, W_SCALE = 0.15, 0.2              # int8 resolution: K, m/s
N_DAYS = 10
DECADES = range(2030, 2100, 10)
BASE = slice("1990", "2019")
CLIM = "gs://weatherbench2/datasets/era5-hourly-climatology/1990-2019_6h_1440x721.zarr"
CMIP_CSV = "https://storage.googleapis.com/cmip6/pangeo-cmip6.csv"
# One model per modeling center, first ensemble member.
MODELS = ["ACCESS-CM2", "AWI-CM-1-1-MR", "BCC-CSM2-MR", "EC-Earth3-Veg",
          "GFDL-ESM4", "MIROC6", "MPI-ESM1-2-HR", "MRI-ESM2-0"]
ANON = {"token": "anon"}


def encode(a: np.ndarray, scale: float) -> str:
    """Quantize to int8 and base64-encode.

    Values are clipped at +/-19 K and +/-25 m/s. Arctic outbreaks can exceed the first limit,
    but the banner's colors already saturate at 10 K and Boulder's value is stored separately.
    """
    if not np.isfinite(a).all():
        raise ValueError("field has missing values")
    return base64.b64encode(np.rint(a / scale).clip(-127, 127).astype(np.int8).tobytes()).decode()


def frame(kind: str, label: str, t: np.ndarray, u: np.ndarray, v: np.ndarray) -> dict:
    # Boulder (40.01 N, 105.27 W): nearest grid point
    j, i = np.abs(LATS - 40.01).argmin(), np.abs(LONS + 105.27).argmin()
    return {"kind": kind, "label": label, "boulder": round(float(t[j, i]), 1),
            "t": encode(t, T_SCALE), "u": encode(u, W_SCALE), "v": encode(v, W_SCALE)}


def get_json(url: str, tries: int = 5) -> object:
    """Fetch JSON, waiting 1, 2, 3... minutes between attempts (rate limits, brief outages)."""
    for k in range(1, tries + 1):
        try:
            with urllib.request.urlopen(url, timeout=90) as r:
                return json.load(r)
        except (OSError, http.client.HTTPException, json.JSONDecodeError) as e:
            if k == tries:
                raise
            print(f"attempt {k} failed ({e}); retrying in {k} min", flush=True)
            time.sleep(60 * k)


def aifs() -> tuple[pd.Timestamp, xr.Dataset]:
    """Latest AIFS run on the banner grid (elevation=nan turns off terrain downscaling)."""
    meta = get_json("https://api.open-meteo.com/data/ecmwf_aifs025_single/static/meta.json")
    init = pd.Timestamp(meta["last_run_initialisation_time"], unit="s")
    names = {"temperature_2m": "t", "wind_u_component_10m": "u", "wind_v_component_10m": "v"}
    la, lo = (a.ravel() for a in np.meshgrid(LATS, LONS, indexing="ij"))
    columns: dict[str, list] = {k: [] for k in names.values()}
    for s in range(0, la.size, 100):
        n = la[s:s + 100].size
        q = urllib.parse.urlencode({
            "latitude": ",".join(f"{x:g}" for x in la[s:s + 100]),
            "longitude": ",".join(f"{x:g}" for x in lo[s:s + 100]),
            "elevation": ",".join(["nan"] * n), "hourly": ",".join(names),
            "models": "ecmwf_aifs025_single", "wind_speed_unit": "ms",
            "forecast_days": N_DAYS + 2}, safe=",")
        for p in get_json("https://api.open-meteo.com/v1/forecast?" + q):
            times = pd.to_datetime(p["hourly"]["time"])
            for k, short in names.items():
                columns[short].append(np.array(p["hourly"][k], dtype=float))
        time.sleep(18)  # stay under the free API's per-minute limit
    shape = (LATS.size, LONS.size, len(times))
    ds = xr.Dataset({k: (("lat", "lon", "time"), np.stack(c).reshape(shape))
                     for k, c in columns.items()}, {"lat": LATS, "lon": LONS, "time": times})
    return init, ds.transpose("time", "lat", "lon")


def era5_clim() -> xr.Dataset:
    ds = xr.open_zarr(CLIM, storage_options=ANON, chunks=None)
    return ds.sel(latitude=LATS, longitude=LONS % 360)


def forecast_frames() -> tuple[str, list[dict]]:
    init, fc = aifs()
    clim = era5_clim()["2m_temperature"]
    frames = []
    for d in range(1, N_DAYS + 1):
        when = init.normalize() + pd.Timedelta(days=d, hours=18)
        f = fc.sel(time=when)
        normal = clim.sel(hour=18, dayofyear=when.day_of_year).values - 273.15
        frames.append(frame("forecast", f"{when:%a} {when.day} {when:%b}", f.t.values - normal,
                            f.u.values, f.v.values))
        print("forecast", frames[-1]["label"], frames[-1]["boulder"])
    return f"{init:%Y-%m-%dT%H:%M:%SZ}", frames


def cmip_warming() -> np.ndarray:
    """(decade, lat, lon) multi-model mean warming relative to 1990-2019."""
    cat = pd.read_csv(CMIP_CSV)
    cat = cat[(cat.table_id == "Amon") & (cat.variable_id == "tas") & (cat.member_id == "r1i1p1f1")]
    members = []
    for m in MODELS:
        parts = []
        for exp in ("historical", "ssp245"):
            row = cat[(cat.source_id == m) & (cat.experiment_id == exp)].sort_values("version").iloc[-1]
            da = xr.open_zarr(row.zstore, storage_options=ANON, chunks=None).tas
            da = da.sel(lat=slice(33, 47), lon=slice(243, 267))
            da = da.sortby("time")                   # some archives store files out of order
            da = da.sel(time=slice("1990", "2014") if exp == "historical" else slice("2015", "2099")).load()
            parts.append(da.drop_vars([c for c in da.coords if c not in ("time", "lat", "lon")]))
        tas = xr.concat(parts, "time", join="override")
        if tas.time.size != 12 * 110 or tas.indexes["time"].has_duplicates:
            raise ValueError(f"{m}: expected 1320 distinct months, got {tas.time.size}")
        weights = tas.time.dt.days_in_month          # calendar-weighted annual means
        mean = lambda s: tas.sel(time=s).weighted(weights.sel(time=s)).mean("time")
        base = mean(BASE)
        warming = xr.concat([mean(slice(str(d), str(d + 9))) - base for d in DECADES], "decade")
        members.append(warming.interp(lat=LATS, lon=LONS % 360).values)
        print(m, np.round(members[-1].mean(axis=(1, 2)), 1))
    return np.mean(members, axis=0)


def projection_frames() -> list[dict]:
    warming = cmip_warming()
    # Annual-mean wind: average of the four daily hours on every 15th day of the year.
    c = era5_clim().isel(dayofyear=slice(0, 365, 15))
    u, v = (c[f"10m_{x}_component_of_wind"].mean(("hour", "dayofyear")).values for x in "uv")
    print("mean wind", np.hypot(u, v).mean().round(2))
    return [frame("projection", f"{d}s", warming[k], u, v) for k, d in enumerate(DECADES)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--forecast", action="store_true", help="refresh only the forecast frames")
    args = ap.parse_args()
    if args.forecast:
        projection = [f for f in json.loads(OUT.read_text())["frames"] if f["kind"] == "projection"]
    else:
        projection = projection_frames()
        print("Boulder warming", [f["boulder"] for f in projection])
    init, forecast = forecast_frames()
    OUT.write_text(json.dumps({
        "init": init, "models": MODELS, "nlat": LATS.size, "nlon": LONS.size, "north": LATS[0],
        "west": LONS[0], "step": 0.25, "tScale": T_SCALE, "wScale": W_SCALE,
        "frames": forecast + projection}) + "\n")
    print(OUT, OUT.stat().st_size)


if __name__ == "__main__":
    main()
