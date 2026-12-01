import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://shorts:shorts@localhost:5432/shorts_test")
os.environ.setdefault("MEDIA_DIR", "/tmp/sf_test_media")
