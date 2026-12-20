import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import connection, models


class MyIntWrapper(int):
    pass


class MyAutoField(models.BigAutoField):
    def from_db_value(self, value, expression, connection):
        if value is None:
            return None
        return MyIntWrapper(value)

    def get_prep_value(self, value):
        if value is None:
            return None
        return int(value)


class AutoModel(models.Model):
    id = MyAutoField(primary_key=True)

    class Meta:
        app_label = "contenttypes"


with connection.schema_editor() as editor:
    editor.create_model(AutoModel)

first = AutoModel.objects.create()
assert isinstance(first.id, MyIntWrapper), (
    "INSERT must apply field converters to the returned primary key; got %r (%s)"
    % (first.id, type(first.id).__name__)
)
fetched = AutoModel.objects.get(pk=int(first.id))
assert isinstance(fetched.id, MyIntWrapper), type(fetched.id)
