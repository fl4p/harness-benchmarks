import os
import sys
import tempfile
from importlib.machinery import ModuleSpec

import django
from django.conf import settings

settings.configure(
    SECRET_KEY="probe",
    INSTALLED_APPS=[],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

import __main__
from django.utils.autoreload import get_child_arguments

old_argv = sys.argv
old_spec = __main__.__spec__
old_file = getattr(__main__, "__file__", None)

with tempfile.TemporaryDirectory() as tmp:
    script = os.path.join(tmp, "probe_pkg", "__main__.py")
    try:
        sys.argv = [script, "runserver", "--noreload"]
        __main__.__spec__ = ModuleSpec("probe_pkg.__main__", loader=None)
        __main__.__file__ = script
        args = get_child_arguments()
    finally:
        sys.argv = old_argv
        __main__.__spec__ = old_spec
        if old_file is None:
            try:
                del __main__.__file__
            except AttributeError:
                pass
        else:
            __main__.__file__ = old_file

assert "-m" in args, "Expected module invocation to be preserved: %r" % (args,)
module_flag_index = args.index("-m")
assert args[module_flag_index + 1] == "probe_pkg", "Expected -m probe_pkg, got %r" % (
    args,
)
assert "runserver" in args, args
