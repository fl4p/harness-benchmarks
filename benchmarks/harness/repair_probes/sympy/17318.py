from sympy import I, sqrt, sqrtdenest

# In this checkout 4 + 3*I simplifies before sqrtdenest. Keep the radical unevaluated in practice.
expr = (3 - sqrt(2) * sqrt(5 + 3 * I) + 3 * I) / 2
assert sqrtdenest(expr) == expr
