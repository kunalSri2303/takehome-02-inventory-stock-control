import os

# Provide a secret for test environment only. Production must set SECRET_KEY in .env.
os.environ.setdefault("SECRET_KEY", "test_secret_key")
