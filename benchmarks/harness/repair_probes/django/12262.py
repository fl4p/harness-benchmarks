import sys
import types

import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=[],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    TEMPLATES=[],
)
django.setup()

from django import template
from django.template import TemplateSyntaxError

probe_tags = types.ModuleType("probe_tags")
probe_tags.register = template.Library()


@probe_tags.register.simple_tag
def hello(*, greeting="hello"):
    return "%s world" % greeting


@probe_tags.register.simple_tag
def hi(*, greeting):
    return "%s world" % greeting


sys.modules["probe_tags"] = probe_tags
engine = template.Engine(libraries={"probe_tags": "probe_tags"})

tpl = engine.from_string("{% load probe_tags %}{% hello greeting='hi' %}")
rendered = tpl.render(template.Context())
assert rendered == "hi world", (
    "simple_tag must accept keyword-only arguments with defaults; got %r" % (rendered,)
)

try:
    engine.from_string("{% load probe_tags %}{% hi greeting='hi' greeting='hello' %}")
except TemplateSyntaxError as exc:
    message = str(exc)
    assert "multiple values for keyword argument 'greeting'" in message, (
        "Duplicate keyword argument should report multiple values, got %r" % message
    )
else:
    raise AssertionError("Duplicate keyword argument must raise TemplateSyntaxError")
