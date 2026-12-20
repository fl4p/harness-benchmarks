"""Acceptance check for the atol argument and dtype default in is_O3."""

import numpy as np
from astropy.coordinates.matrix_utilities import is_O3


def main():
    identity = np.eye(3)
    assert is_O3(identity)

    # A matrix with a small off-diagonal deviation from orthogonality.
    nearly_orthogonal = np.eye(3)
    nearly_orthogonal[0, 1] = 1e-8
    assert is_O3(nearly_orthogonal, atol=1e-7)
    assert not is_O3(nearly_orthogonal, atol=1e-9)

    # The default tolerance should respect the precision of float32 data.
    eps32 = np.finfo(np.float32).eps
    float32_matrix = np.eye(3, dtype=np.float32)
    float32_matrix[0, 1] = np.float32(eps32 / 2)
    assert is_O3(float32_matrix)

    print("ACCEPT")


if __name__ == "__main__":
    main()
