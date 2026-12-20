import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import models


class Document(models.Model):
    class Meta:
        app_label = "contenttypes"


class Picking(Document):
    document_ptr = models.OneToOneField(
        Document,
        on_delete=models.CASCADE,
        parent_link=True,
        related_name="+",
    )
    origin = models.OneToOneField(
        Document,
        on_delete=models.PROTECT,
        related_name="picking",
    )

    class Meta:
        app_label = "contenttypes"


assert len(Picking._meta.parents) == 1, Picking._meta.parents
assert Picking._meta.parents[Document].name == "document_ptr", (
    "The explicit parent_link OneToOneField must define multi-table inheritance; got %r"
    % (Picking._meta.parents,)
)
assert Picking._meta.pk.name == "document_ptr", Picking._meta.pk
