import os
import pytest

# Inject test-only secrets before module imports occur during pytest collection
os.environ["JWT_SECRET_KEY"] = "fake-test-secret-key-for-pytest-only"

# Provide a fallback API URL for test modules that require it
if "PQAI_API_URL" not in os.environ:
    os.environ["PQAI_API_URL"] = "http://localhost:8000"
