import json

from errors import ConflictError, NotFoundError, ValidationError
from storage import default_storage, new_id, now
from team_base import TeamBase
from validators import id_list, parse, text

NAME_MAX = 64
DESC_MAX = 128
MAX_USERS = 50


class TeamService(TeamBase):
    def __init__(self, storage=None):
        self.db = storage or default_storage()

    # ---- helpers ----
    def _team(self, team_id):
        team = self.db.teams.get(team_id)
        if team is None:
            raise NotFoundError(f"team '{team_id}' not found")
        return team

    def _user(self, user_id):
        user = self.db.users.get(user_id)
        if user is None:
            raise NotFoundError(f"user '{user_id}' not found")
        return user

    @staticmethod
    def _view(team):
        return {"name": team["name"], "description": team["description"],
                "creation_time": team["creation_time"], "admin": team["admin"]}

    # ---- API ----
    def create_team(self, request: str) -> str:
        data = parse(request, ("name", "description", "admin"))
        name = text(data["name"], "name", NAME_MAX)
        desc = text(data["description"], "description", DESC_MAX, allow_empty=True)
        self._user(data["admin"])
        with self.db.lock:
            if self.db.teams.id_by_name(name):
                raise ConflictError(f"team name '{name}' already exists")
            team_id = new_id()
            self.db.teams.save(team_id, {
                "id": team_id, "name": name, "description": desc, "admin": data["admin"],
                "creation_time": now(), "users": [data["admin"]]})  # admin member hota hai
        return json.dumps({"id": team_id})

    def list_teams(self) -> str:
        return json.dumps([self._view(t) for t in self.db.teams.values()])

    def describe_team(self, request: str) -> str:
        return json.dumps(self._view(self._team(parse(request, ("id",))["id"])))

    def update_team(self, request: str) -> str:
        data = parse(request, ("id", "team"))
        changes = data["team"]
        if not isinstance(changes, dict):
            raise ValidationError("'team' must be an object")
        with self.db.lock:
            team = dict(self._team(data["id"]))
            team["users"] = list(team["users"])
            if "name" in changes:
                name = text(changes["name"], "name", NAME_MAX)
                owner = self.db.teams.id_by_name(name)
                if owner and owner != team["id"]:
                    raise ConflictError(f"team name '{name}' already exists")
                team["name"] = name
            if "description" in changes:
                team["description"] = text(changes["description"], "description",
                                           DESC_MAX, allow_empty=True)
            if "admin" in changes:
                self._user(changes["admin"])
                if changes["admin"] not in team["users"]:
                    if len(team["users"]) >= MAX_USERS:
                        raise ValidationError(f"team cannot have more than {MAX_USERS} users")
                    team["users"].append(changes["admin"])
                team["admin"] = changes["admin"]
            self.db.teams.save(team["id"], team)
        return json.dumps({"status": "success"})

    def add_users_to_team(self, request: str):
        data = parse(request, ("id", "users"))
        users = id_list(data["users"], "users", MAX_USERS)
        with self.db.lock:
            team = dict(self._team(data["id"]))
            for uid in users:
                self._user(uid)
            members = list(team["users"])
            members += [u for u in users if u not in members]   # dobara add karna safe hai
            if len(members) > MAX_USERS:
                raise ValidationError(f"team cannot have more than {MAX_USERS} users")
            team["users"] = members
            self.db.teams.save(team["id"], team)
        return json.dumps({"status": "success"})

    def remove_users_from_team(self, request: str):
        data = parse(request, ("id", "users"))
        users = set(id_list(data["users"], "users", MAX_USERS))
        with self.db.lock:
            team = dict(self._team(data["id"]))
            if team["admin"] in users:
                raise ValidationError("team admin cannot be removed; change the admin first")
            busy = {t["user_id"] for b in self.db.boards.values() if b["team_id"] == team["id"]
                    for t in b["tasks"].values() if t["status"] != "COMPLETE"}
            if users & busy:
                raise ConflictError("cannot remove users that still have incomplete tasks")
            team["users"] = [u for u in team["users"] if u not in users]
            self.db.teams.save(team["id"], team)
        return json.dumps({"status": "success"})

    def list_team_users(self, request: str):
        team = self._team(parse(request, ("id",))["id"])
        out = []
        for uid in team["users"]:
            u = self.db.users.get(uid)
            out.append({"id": uid, "name": u["name"], "display_name": u["display_name"]})
        return json.dumps(out)