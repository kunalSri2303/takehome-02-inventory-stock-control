import os

# Provide a strong deterministic secret for tests only. Production must configure SECRET_KEY via its secret manager.
os.environ.setdefault("SECRET_KEY", "phase8-test-only-signing-key-32-bytes-minimum")
