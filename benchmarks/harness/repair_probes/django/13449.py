import datetime
from decimal import Decimal

import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import connection, models
from django.db.models import F, Window
from django.db.models.functions import Lag


class LagTest(models.Model):
    modified = models.DateField()
    data = models.FloatField()
    amount = models.DecimalField(max_digits=7, decimal_places=4)

    class Meta:
        app_label = "contenttypes"


with connection.schema_editor() as editor:
    editor.create_model(LagTest)

LagTest.objects.create(
    modified=datetime.date(2020, 1, 1),
    data=1.0,
    amount=Decimal("1.0000"),
)

qs = LagTest.objects.all().annotate(
    w=Window(
        expression=Lag("amount", 7),
        partition_by=[F("modified")],
        order_by=F("modified").asc(),
    )
)
rows = list(qs)
assert len(rows) == 1, rows
