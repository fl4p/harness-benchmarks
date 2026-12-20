import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=[],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.contrib.admindocs.utils import parse_docstring

title, body, _ = parse_docstring("Summary.\n\n    Body.\n    ")
assert title == "Summary." and body == "Body.", (title, body)
