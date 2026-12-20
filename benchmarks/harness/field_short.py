"""Exploratory paired replication with shorter instructions and required labels."""

from copy import deepcopy
from pathlib import Path
import random

import field_run as field

SHORT = (
    "Briefly describe the action in the user's language. Use active voice and "
    "plain words. Omit command text, flags, paths and internal reasoning."
)
ARMS = ("required", "short")
base_manifest = field.manifest


def schedule(ids):
    rng = random.Random(2026121803)
    order = sorted(ids)
    rng.shuffle(order)
    for i, task in enumerate(order):
        for arm in ARMS if i % 2 else ARMS[::-1]:
            yield [1, task, arm]


def manifest(plan):
    data = base_manifest(plan)
    data["hashes"][Path(__file__).name] = field.run.hs.digest(Path(__file__))
    return data


def configure():
    short = deepcopy(field.native)
    short[0]["function"]["parameters"]["properties"]["description"]["description"] = (
        SHORT
    )
    field.schemas = {"required": field.native, "short": short}
    field.ARMS = ARMS
    field.schedule = schedule
    field.manifest = manifest
    field.configure()


if __name__ == "__main__":
    configure()
    field.run.main()
