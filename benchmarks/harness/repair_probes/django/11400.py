import django
from django.conf import settings

settings.configure(
    DEBUG=False,
    SECRET_KEY="probe",
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    INSTALLED_APPS=[
        "django.contrib.admin",
        "django.contrib.auth",
        "django.contrib.contenttypes",
        "django.contrib.sessions",
        "django.contrib.messages",
    ],
    MIDDLEWARE=[],
    ROOT_URLCONF=__name__,
    ALLOWED_HOSTS=["*"],
    TEMPLATES=[
        {
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "APP_DIRS": True,
        }
    ],
)
django.setup()

from django.contrib import admin
from django.contrib.admin.filters import (
    RelatedFieldListFilter,
    RelatedOnlyFieldListFilter,
)
from django.db import connection, models
from django.test import RequestFactory


class Category(models.Model):
    name = models.CharField(max_length=50)

    class Meta:
        app_label = "contenttypes"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Book(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE)

    class Meta:
        app_label = "contenttypes"


class AllowAllUser:
    is_active = True
    is_staff = True
    is_superuser = True

    def has_perm(self, perm, obj=None):
        return True

    def has_module_perms(self, app_label):
        return True


class CategoryAdmin(admin.ModelAdmin):
    pass


class BookAdmin(admin.ModelAdmin):
    list_filter = ["category"]


site = admin.AdminSite(name="probe_admin")
site.register(Category, CategoryAdmin)
site.register(Book, BookAdmin)

with connection.schema_editor() as editor:
    editor.create_model(Category)
    editor.create_model(Book)

zulu = Category.objects.create(name="Zulu")
alpha = Category.objects.create(name="Alpha")
mike = Category.objects.create(name="Mike")
Book.objects.create(category=zulu)
Book.objects.create(category=alpha)
Book.objects.create(category=mike)

request = RequestFactory().get("/")
request.user = AllowAllUser()
category_admin = site._registry[Category]
book_admin = site._registry[Book]
field = Book._meta.get_field("category")

related = RelatedFieldListFilter(field, request, {}, Book, book_admin, "category")
labels = [label for _, label in related.lookup_choices]
assert labels == ["Alpha", "Mike", "Zulu"], (
    "RelatedFieldListFilter should fall back to Category.Meta.ordering; got %r"
    % (labels,)
)

category_admin.ordering = ["-name"]
related_only = RelatedOnlyFieldListFilter(
    field, request, {}, Book, book_admin, "category"
)
labels_only = [label for _, label in related_only.lookup_choices]
assert labels_only == ["Zulu", "Mike", "Alpha"], (
    "RelatedOnlyFieldListFilter should honor the related ModelAdmin ordering; got %r"
    % (labels_only,)
)
