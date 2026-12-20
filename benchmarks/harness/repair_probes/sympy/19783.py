from sympy.physics.quantum import Dagger, Operator
from sympy.physics.quantum.operator import IdentityOperator

op = Dagger(Operator("T"))
assert op * IdentityOperator() == op
