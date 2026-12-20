from sympy import Eq, Limit, S, Symbol, sstr

x = Symbol("x")
for expr in [Eq(x, S.Half), Limit(x, x, S.Half)]:
    result = sstr(expr, sympy_integers=True)
    assert "S(1)/2" in result, result
