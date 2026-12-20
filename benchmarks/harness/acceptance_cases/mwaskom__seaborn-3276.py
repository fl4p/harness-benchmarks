"""Acceptance check for heatmap norm=None preserving vmin/vmax."""

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns


def main():
    data = np.array([[10.0, 20.0], [30.0, 40.0]])

    fig_without_norm, ax_without_norm = plt.subplots()
    try:
        sns.heatmap(
            data,
            vmin=0.0,
            vmax=1.0,
            cbar=False,
            ax=ax_without_norm,
        )
        clim_without_norm = ax_without_norm.collections[0].get_clim()
    finally:
        plt.close(fig_without_norm)

    fig_with_norm, ax_with_norm = plt.subplots()
    try:
        sns.heatmap(
            data,
            vmin=0.0,
            vmax=1.0,
            norm=None,
            cbar=False,
            ax=ax_with_norm,
        )
        clim_with_norm = ax_with_norm.collections[0].get_clim()
    finally:
        plt.close(fig_with_norm)

    assert clim_without_norm == (0.0, 1.0)
    assert clim_with_norm == (0.0, 1.0)
    assert clim_with_norm == clim_without_norm

    print("ACCEPT")


if __name__ == "__main__":
    main()
