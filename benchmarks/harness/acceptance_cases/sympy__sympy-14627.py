"""Acceptance check for binomial(n, n) evaluating directly to 1."""

from sympy import Symbol, binomial

n = Symbol("n", integer=True, positive=True)
result = binomial(n, n)

assert result == 1, "binomial(n, n) should evaluate to 1, got {}".format(result)

print("ACCEPT")
