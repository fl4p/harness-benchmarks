"""Acceptance checks for lens_makers_formula with plano and thick lenses."""

from sympy import Abs, Rational, oo, simplify
from sympy.physics.optics import lens_makers_formula


def check_focal_magnitude(actual, expected, label):
    difference = simplify(Abs(actual) - expected)
    assert difference == 0, "{}: expected focal length magnitude {}, got {}".format(
        label, expected, actual
    )


# Thick biconvex lens in air: n=2, R1=1, R2=-1, thickness d=1.
thick_focal = lens_makers_formula(2, 1, 1, -1, 1)
check_focal_magnitude(thick_focal, Rational(2, 3), "thick lens")

# Plano-convex and plano-concave lenses in air have |f| = R / (n - 1).
# With n=2 and |R|=2, both focal lengths have magnitude 2.
plano_cases = (
    (2, oo, "plano-convex, curved first surface"),
    (-2, oo, "plano-concave, curved first surface"),
    (oo, -2, "plano-convex, curved second surface"),
    (oo, 2, "plano-concave, curved second surface"),
)
for radius1, radius2, label in plano_cases:
    focal = lens_makers_formula(2, 1, radius1, radius2)
    check_focal_magnitude(focal, Rational(2, 1), label)

print("ACCEPT")
