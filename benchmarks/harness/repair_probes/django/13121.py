import datetime

import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import connection, models
from django.db.models import F


class Experiment(models.Model):
    estimated_time = models.DurationField()

    class Meta:
        app_label = "contenttypes"


with connection.schema_editor() as editor:
    editor.create_model(Experiment)

Experiment.objects.create(estimated_time=datetime.timedelta(days=2))

rows = list(
    Experiment.objects.annotate(
        duration=F("estimated_time") + datetime.timedelta(days=1)
    )
)
assert len(rows) == 1, rows
assert rows[0].duration == datetime.timedelta(days=3), (
    "Duration expression should evaluate to a timedelta of 3 days; got %r"
    % (rows[0].duration,)
)
