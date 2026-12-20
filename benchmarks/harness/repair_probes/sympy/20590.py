from sympy import Symbol

assert not hasattr(Symbol("s"), "__dict__")
