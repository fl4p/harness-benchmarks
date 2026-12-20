import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import connection, models
from django.db.models import Value


class Publisher(models.Model):
    name = models.CharField(max_length=50)

    class Meta:
        app_label = "contenttypes"

    def __str__(self):
        return self.name


class Book(models.Model):
    title = models.CharField(max_length=50)
    pages = models.IntegerField()
    publisher = models.ForeignKey(Publisher, on_delete=models.CASCADE)

    class Meta:
        app_label = "contenttypes"


with connection.schema_editor() as editor:
    editor.create_model(Publisher)
    editor.create_model(Book)

apress = Publisher.objects.create(name="Apress")
sams = Publisher.objects.create(name="Sams")
small = Publisher.objects.create(name="Small Press")
Book.objects.create(title="Big 1", pages=500, publisher=apress)
Book.objects.create(title="Big 2", pages=450, publisher=sams)
Book.objects.create(title="Small", pages=100, publisher=small)

long_books_qs = (
    Book.objects.filter(pages__gt=400)
    .annotate(book_annotate=Value(1))
    .alias(book_alias=Value(1))
)
publisher_books_qs = Publisher.objects.filter(book__in=long_books_qs).values_list(
    "name", flat=True
)
names = sorted(publisher_books_qs)
assert names == ["Apress", "Sams"], (
    "Subquery used with __in must select only the primary key after annotate().alias(); got %r"
    % (names,)
)
