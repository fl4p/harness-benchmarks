import os
import tempfile

import django
from django.conf import settings

with tempfile.TemporaryDirectory(prefix="django-static-probe-") as static_root:
    settings.configure(
        DEBUG=False,
        SECRET_KEY="probe",
        INSTALLED_APPS=["django.contrib.staticfiles"],
        DATABASES={
            "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
        },
        STATIC_ROOT=static_root,
        STATIC_URL="/static/",
    )
    django.setup()

    from django.contrib.staticfiles.storage import ManifestStaticFilesStorage

    files = {
        "a.css": 'a { background: url("b.css"); }\n',
        "b.css": 'b { background: url("c.css"); }\n',
        "c.css": 'c { background: url("d.css"); }\n',
        "d.css": 'd { background: url("e.css"); }\n',
        "e.css": 'e { background: url("f.css"); }\n',
        "f.css": "f { color: black; }\n",
    }
    for name, content in files.items():
        with open(os.path.join(static_root, name), "w") as handle:
            handle.write(content)

    storage = ManifestStaticFilesStorage(location=static_root, base_url="/static/")
    results = list(storage.post_process({name: (storage, name) for name in files}))
    names = [name for name, hashed_name, processed in results]
    assert len(names) == len(set(names)), (
        "post_process() must yield each original file only once; got %r" % (names,)
    )
    assert set(names) == set(files), (
        "post_process() should yield each original file; got %r" % (names,)
    )
