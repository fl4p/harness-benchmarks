"""Resume with more time for Podman cleanup after the worker has finished."""

import subprocess

import cross_run


def stop(name):
    subprocess.run(
        ["podman", "rm", "-f", name], capture_output=True, timeout=180, check=True
    )


if __name__ == "__main__":
    cross_run.rt.stop_trial_container = stop
    cross_run.main()
