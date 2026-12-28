import hashlib
import os
from pathlib import Path

os.environ["SECRET_KEY"] = "made-up-test-key"

from .settings import *  # noqa: E402, F403

ALLOWED_HOSTS = ["testserver", "localhost"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
DATABASES["default"] |= {  # noqa: F405
    "NAME": "test",
    "USER": "test",
    "PASSWORD": "test-only",
    "HOST": "127.0.0.1",
    "PORT": os.environ.get("TEST_POSTGRES_PORT", "55450"),
}

# Test databases are kept between runs. A changed migration changes the name, so none is stale. Every
# folder has its own, so agents that work side by side do not disturb each other.
_migrations = sorted(Path(__file__).parent.glob("*/migrations/0*.py"))
_parts = [str(Path(__file__)).encode(), *(path.read_bytes() for path in _migrations)]
_version = hashlib.sha256(b"".join(_parts)).hexdigest()[:10]
DATABASES["default"]["TEST"] = {"NAME": f"test_{_version}"}  # noqa: F405
