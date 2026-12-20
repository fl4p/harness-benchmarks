import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import models


class FooBar(models.Model):
    foo_bar = models.CharField(
        max_length=10,
        choices=[("1", "foo"), ("2", "bar")],
    )

    class Meta:
        app_label = "contenttypes"

    def get_foo_bar_display(self):
        return "something"

    def __str__(self):
        return self.get_foo_bar_display()


obj = FooBar(foo_bar="1")
assert obj.get_foo_bar_display() == "something", (
    "A model method overriding get_FOO_display() must not be replaced; got %r"
    % (obj.get_foo_bar_display(),)
)
assert str(obj) == "something", (
    "str() should call the overridden get_FOO_display(); got %r" % (str(obj),)
)
