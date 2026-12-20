from sympy.utilities.iterables import partitions

entries = list(partitions(4))
assert len(entries) == 5
assert len({id(p) for p in entries}) == 5, entries
assert {4: 1} in entries and {1: 4} in entries
