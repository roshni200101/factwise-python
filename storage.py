import json
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex


class Collection:
    """Ek JSON file = ek collection (users, teams ya boards)."""

    def __init__(self, path: Path, unique_name: bool = False):
        self.path = path
        self.items: dict = {}
        self.name_index = {} if unique_name else None
        if path.exists():
            self.items = json.loads(path.read_text() or "{}")
            if unique_name:
                self.name_index = {v["name"].lower(): k for k, v in self.items.items()}

    def get(self, item_id):
        return self.items.get(item_id)

    def values(self):
        return self.items.values()

    def id_by_name(self, name):
        return self.name_index.get(name.lower())

    def save(self, item_id, item):
        old = self.items.get(item_id)
        if self.name_index is not None:
            if old:
                self.name_index.pop(old["name"].lower(), None)
            self.name_index[item["name"].lower()] = item_id
        self.items[item_id] = item
        self.flush()

    def flush(self):
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w") as fh:
            json.dump(self.items, fh, indent=2)
        os.replace(tmp, self.path)


class Storage:
    """Saari collections ek jagah, aur ek lock jo read-modify-write ko safe rakhta hai."""

    def __init__(self, db_dir: Path, out_dir: Path):
        db_dir, out_dir = Path(db_dir), Path(out_dir)
        db_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        self.out_dir = out_dir
        self.lock = threading.RLock()
        self.users = Collection(db_dir / "users.json", unique_name=True)
        self.teams = Collection(db_dir / "teams.json", unique_name=True)
        self.boards = Collection(db_dir / "boards.json")


_default = None


def default_storage() -> Storage:
    """Django settings se paths leke ek hi Storage poore program mein use hota hai."""
    global _default
    if _default is None:
        from django.conf import settings
        if not settings.configured:
            import settings as project_settings
            settings.configure(**{k: getattr(project_settings, k)
                                  for k in dir(project_settings) if k.isupper()})
        _default = Storage(settings.DB_DIR, settings.OUT_DIR)
    return _default