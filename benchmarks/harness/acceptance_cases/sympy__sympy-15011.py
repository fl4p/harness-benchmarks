"""Acceptance checks for lambdifying MatrixSymbols with curly-brace names."""

import sympy as sy


def as_nested_rows(value):
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, (list, tuple)) and value:
        if not isinstance(value[0], (list, tuple)):
            return [[item] for item in value]
        return [list(row) for row in value]
    raise AssertionError("unexpected lambdify result shape: {!r}".format(value))


curly_vector = sy.MatrixSymbol("{v}", 2, 1)

for options in ({}, {"dummify": True}):
    func = sy.lambdify(curly_vector, curly_vector, **options)
    result = func([[3.0], [4.0]])
    assert as_nested_rows(result) == [[3.0], [4.0]], (
        "lambdify with options {!r} did not preserve the matrix".format(options)
    )

print("ACCEPT")
