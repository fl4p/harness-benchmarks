"""Acceptance check for converting CCDData to an ImageHDU."""

import os
import tempfile

import numpy as np
from astropy.io import fits
from astropy.nddata import CCDData


def main():
    data = np.arange(6, dtype=np.float32).reshape(2, 3)
    ccd = CCDData(data=data, unit="adu")

    hdul = ccd.to_hdu(as_image_hdu=True)
    assert len(hdul) >= 1
    assert type(hdul[0]) is fits.ImageHDU
    np.testing.assert_array_equal(hdul[0].data, data)

    # The default behavior should still put the data in a PrimaryHDU.
    default_hdul = ccd.to_hdu()
    assert isinstance(default_hdul[0], fits.PrimaryHDU)

    # Exercise using the returned ImageHDU as an extension in a FITS file.
    fd, path = tempfile.mkstemp(suffix=".fits", dir="/tmp")
    os.close(fd)
    try:
        fits.HDUList([fits.PrimaryHDU(), hdul[0]]).writeto(path, overwrite=True)
        with fits.open(path) as read_hdul:
            assert len(read_hdul) == 2
            assert isinstance(read_hdul[1], fits.ImageHDU)
            np.testing.assert_array_equal(read_hdul[1].data, data)
    finally:
        if os.path.exists(path):
            os.remove(path)

    print("ACCEPT")


if __name__ == "__main__":
    main()
