"""Acceptance check for DataArray resampling mapped to a Dataset."""

import numpy as np
import pandas as pd
import xarray as xr

time = pd.to_datetime(["2000-01-01", "2000-07-01", "2001-01-01", "2001-07-01"])
da = xr.DataArray(
    np.array([1.0, 3.0, 5.0, 9.0]),
    dims=("time",),
    coords={"time": time},
    name="air",
)

result = da.resample(time="YS").map(lambda group: group.mean("time").to_dataset())

assert isinstance(result, xr.Dataset), (
    "resampling a DataArray with a Dataset-returning function should produce "
    "a Dataset, got {!r}".format(type(result))
)
assert "air" in result.data_vars, "expected data variable 'air' in result"
np.testing.assert_allclose(result["air"].values, [2.0, 7.0])
assert result.sizes["time"] == 2, "expected one result per resampled year"

print("ACCEPT")
