import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=[],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.utils.html import json_script

html = json_script("hello")
expected = '<script type="application/json">"hello"</script>'
assert html == expected, "json_script() should allow omitting element_id; got %r" % (
    str(html),
)
