"""Acceptance check for the infinite product defining sinc(a)."""

from sympy import Product, oo, pi, product, simplify, sinc, symbols

a, n = symbols("a n")
result = product(1 - a**2 / (n * pi) ** 2, (n, 1, oo))

assert result != 0, "product(1 - a**2/(n*pi)**2, (n, 1, oo)) incorrectly evaluated to 0"

# The issue requires that the product not be wrongly collapsed to 0.
# If an implementation evaluates it, the closed form must be sinc(a).
if not isinstance(result, Product):
    difference = simplify(result - sinc(a))
    assert difference == 0, "evaluated infinite product is {}, expected sinc(a)".format(
        result
    )

print("ACCEPT")
