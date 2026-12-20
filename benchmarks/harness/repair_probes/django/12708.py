import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import connection, models
from django.db.migrations.operations.models import AlterIndexTogether, CreateModel
from django.db.migrations.state import ProjectState

create = CreateModel(
    name="Item",
    fields=[
        ("id", models.AutoField(primary_key=True)),
        ("a", models.IntegerField()),
        ("b", models.IntegerField()),
    ],
    options={
        "unique_together": {("a", "b")},
        "index_together": {("a", "b")},
    },
)
state0 = ProjectState()
state1 = state0.clone()
create.state_forwards("probe", state1)
with connection.schema_editor() as editor:
    create.database_forwards("probe", editor, state0, state1)

alter = AlterIndexTogether(name="Item", index_together=set())
state2 = state1.clone()
alter.state_forwards("probe", state2)
with connection.schema_editor() as editor:
    alter.database_forwards("probe", editor, state1, state2)

with connection.cursor() as cursor:
    constraints = connection.introspection.get_constraints(cursor, "probe_item")

unique_columns = [
    tuple(constraint["columns"])
    for constraint in constraints.values()
    if constraint.get("unique") and not constraint.get("primary_key")
]
assert ("a", "b") in unique_columns, (
    "The unique_together constraint should remain after removing index_together; got %r"
    % (constraints,)
)
assert not any(
    constraint.get("index")
    and not constraint.get("unique")
    and tuple(constraint["columns"]) == ("a", "b")
    for constraint in constraints.values()
), "The removed index_together should no longer exist"
