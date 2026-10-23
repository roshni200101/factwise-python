from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_DIR = BASE_DIR / "db"     # yahan data save hoga
OUT_DIR = BASE_DIR / "out"   # yahan exported boards aayenge

SECRET_KEY = "not-used-no-web-server"
DEBUG = False
INSTALLED_APPS: list = []
DATABASES: dict = {}
USE_TZ = True