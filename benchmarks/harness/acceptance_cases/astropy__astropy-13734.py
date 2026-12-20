"""Acceptance check for fixed-width table name and unit header rows."""

import io

import numpy as np
from astropy import units as u
from astropy.io import ascii
from astropy.table import Table


def main():
    # Read a fixed-width table with a name row followed by a unit row.
    table_lines = [
        "wave  flux  ",
        "nm    erg   ",
        "500.0 1.0   ",
        "600.0 2.0   ",
    ]
    table = ascii.read(
        table_lines,
        format="fixed_width",
        col_starts=[0, 6],
        header_rows=["name", "unit"],
    )
    assert list(table.colnames) == ["wave", "flux"]
    assert [str(table["wave"].unit), str(table["flux"].unit)] == ["nm", "erg"]
    assert list(table["wave"]) == [500.0, 600.0]
    assert list(table["flux"]) == [1.0, 2.0]

    # Write both the name and unit rows and verify a lossless round trip.
    output_table = Table(
        rows=[(500.0, 1.0), (600.0, 2.0)],
        names=("wave", "flux"),
        dtype=(float, float),
    )
    output_table["wave"].unit = u.nm
    output_table["flux"].unit = u.erg

    buffer = io.StringIO()
    ascii.write(
        output_table,
        buffer,
        format="fixed_width",
        header_rows=["name", "unit"],
    )
    written = buffer.getvalue()

    round_trip = ascii.read(
        written,
        format="fixed_width",
        header_rows=["name", "unit"],
    )
    assert list(round_trip.colnames) == ["wave", "flux"]
    assert [str(round_trip["wave"].unit), str(round_trip["flux"].unit)] == [
        "nm",
        "erg",
    ]
    np.testing.assert_allclose(round_trip["wave"], [500.0, 600.0])
    np.testing.assert_allclose(round_trip["flux"], [1.0, 2.0])

    print("ACCEPT")


if __name__ == "__main__":
    main()
