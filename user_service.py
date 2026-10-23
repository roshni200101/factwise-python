import json

from errors import ConflictError, NotFoundError, ValidationError
from storage import default_storage, new_id, now
from user_base import UserBase
from validators import parse, text

NAME_MAX = 64
DISPLAY_MAX = 64


class UserService(UserBase):
    def __init__(self, storage=None):
        self.db = storage or default_storage()

    def _get(self, user_id):
        user = self.db.users.get(user_id)
        if user is None:
            raise NotFoundError(f"user '{user_id}' not found")
        return user

    def create_user(self, request: str) -> str:
        data = parse(request, ("name", "display_name"))
        name = text(data["name"], "name", NAME_MAX)
        display = text(data["display_name"], "display_name", DISPLAY_MAX)
        with self.db.lock:
            if self.db.users.id_by_name(name):
                raise ConflictError(f"user name '{name}' already exists")
            user_id = new_id()
            self.db.users.save(user_id, {"id": user_id, "name": name,
                                         "display_name": display, "creation_time": now()})
        return json.dumps({"id": user_id})

    def list_users(self) -> str:
        return json.dumps([{"id": u["id"], "name": u["name"], "display_name": u["display_name"],
                            "creation_time": u["creation_time"]} for u in self.db.users.values()])

    def describe_user(self, request: str) -> str:
        user = self._get(parse(request, ("id",))["id"])
        return json.dumps({"name": user["name"], "description": user["display_name"],
                           "display_name": user["display_name"],
                           "creation_time": user["creation_time"]})

    def update_user(self, request: str) -> str:
        data = parse(request, ("id", "user"))
        changes = data["user"]
        if not isinstance(changes, dict):
            raise ValidationError("'user' must be an object")
        with self.db.lock:
            user = dict(self._get(data["id"]))
            if "name" in changes:
                name = text(changes["name"], "name", NAME_MAX)
                if name != user["name"]:
                    raise ValidationError("user name cannot be updated")
            if "display_name" in changes:
                user["display_name"] = text(changes["display_name"], "display_name", DISPLAY_MAX)
            self.db.users.save(user["id"], user)
        return json.dumps({"status": "success"})

    def get_user_teams(self, request: str) -> str:
        user_id = parse(request, ("id",))["id"]
        self._get(user_id)
        return json.dumps([{"name": t["name"], "description": t["description"],
                            "creation_time": t["creation_time"]}
                           for t in self.db.teams.values() if user_id in t["users"]])