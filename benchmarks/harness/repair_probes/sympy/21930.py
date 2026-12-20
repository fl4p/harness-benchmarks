from sympy import Symbol, latex
from sympy.physics.secondquant import B, Bd, Commutator

a = Symbol("0")
formula = latex(Commutator(Bd(a) ** 2, B(a)))
assert r"\dagger" in formula and "2" in formula, formula
assert r"b^\dagger_{0}^{2}" not in formula, formula
