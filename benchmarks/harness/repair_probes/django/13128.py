import datetime

import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import models
from django.db.models import DurationField, F, Value


class Experiment(models.Model):
    start = models.DateTimeField()
    end = models.DateTimeField()

    class Meta:
        app_label = "contenttypes"


qs = Experiment.objects.annotate(
    delta=F("end")
    - F("start")
    + Value(datetime.timedelta(), output_field=DurationField())
)
annotation = qs.query.annotations["delta"]
output_field = annotation.output_field
assert isinstance(output_field, DurationField), (
    "Temporal subtraction should resolve to DurationField without ExpressionWrapper; got %r"
    % (output_field,)
)
