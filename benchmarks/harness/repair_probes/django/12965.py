import django
from django.conf import settings

settings.configure(
    DEBUG=True,
    SECRET_KEY="probe",
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import connection, models
from django.test.utils import CaptureQueriesContext


class Alphabet(models.Model):
    name = models.CharField(max_length=10)

    class Meta:
        app_label = "contenttypes"


with connection.schema_editor() as editor:
    editor.create_model(Alphabet)

Alphabet.objects.create(name="a")
Alphabet.objects.create(name="b")
Alphabet.objects.create(name="c")

with CaptureQueriesContext(connection) as captured:
    deleted, per_model = Alphabet.objects.all().delete()

sql = " ".join(query["sql"] for query in captured.captured_queries)
assert "delete" in sql.lower(), sql
assert "select" not in sql.lower(), (
    "Deleting an unfiltered queryset must not add an id IN (SELECT ...) subquery: %s"
    % sql
)
assert deleted == 3, (deleted, per_model)
assert Alphabet.objects.count() == 0
