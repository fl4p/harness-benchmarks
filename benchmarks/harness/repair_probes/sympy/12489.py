from sympy.combinatorics import Permutation


class Rotation(Permutation):
    pass


p = Rotation([1, 2, 0])
assert isinstance(p, Rotation), type(p)
assert p(1) == 2
assert isinstance(p * p, Rotation), type(p * p)
assert isinstance(~p, Rotation), type(~p)
