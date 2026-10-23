import json
import re

from errors import ConflictError, NotFoundError, ValidationError
from project_board_base import ProjectBoardBase
from storage import default_storage, new_id, now
from validators import parse, text

NAME_MAX = 64
DESC_MAX = 128
STATUSES = ("OPEN", "IN_PROGRESS", "COMPLETE")


class BoardService(ProjectBoardBase):
    def __init__(self, storage=None):
        self.db = storage or default_storage()

    # ---- helpers ----
    def _board(self, board_id):
        board = self.db.boards.get(board_id)
        if board is None:
            raise NotFoundError(f"board '{board_id}' not found")
        return board

    @staticmethod
    def _require_open(board):
        if board["status"] != "OPEN":
            raise ConflictError("board is CLOSED")

    # ---- API ----
    def create_board(self, request: str):
        data = parse(request, ("name", "description", "team_id"))
        name = text(data["name"], "name", NAME_MAX)
        desc = text(data["description"], "description", DESC_MAX, allow_empty=True)
        created = data.get("creation_time") or now()
        if not isinstance(created, str):
            raise ValidationError("'creation_time' must be a string")
        with self.db.lock:
            if self.db.teams.get(data["team_id"]) is None:
                raise NotFoundError(f"team '{data['team_id']}' not found")
            if any(b["team_id"] == data["team_id"] and b["name"].lower() == name.lower()
                   for b in self.db.boards.values()):
                raise ConflictError(f"board '{name}' already exists for this team")
            board_id = new_id()
            self.db.boards.save(board_id, {
                "id": board_id, "name": name, "description": desc, "team_id": data["team_id"],
                "status": "OPEN", "creation_time": created, "end_time": None, "tasks": {}})
        return json.dumps({"id": board_id})

    def close_board(self, request: str) -> str:
        with self.db.lock:
            board = dict(self._board(parse(request, ("id",))["id"]))
            self._require_open(board)
            if any(t["status"] != "COMPLETE" for t in board["tasks"].values()):
                raise ConflictError("all tasks must be COMPLETE before closing the board")
            board["status"], board["end_time"] = "CLOSED", now()
            self.db.boards.save(board["id"], board)
        return json.dumps({"status": "success"})

    def add_task(self, request: str) -> str:
        # base docstring mein board id nahi hai, isliye "board_id" liya hai
        data = parse(request, ("board_id", "title", "description", "user_id"))
        title = text(data["title"], "title", NAME_MAX)
        desc = text(data["description"], "description", DESC_MAX, allow_empty=True)
        created = data.get("creation_time") or now()
        with self.db.lock:
            board = self._board(data["board_id"])
            self._require_open(board)
            team = self.db.teams.get(board["team_id"])
            if data["user_id"] not in team["users"]:
                raise ValidationError("task can only be assigned to a member of the board's team")
            if any(t["title"].lower() == title.lower() for t in board["tasks"].values()):
                raise ConflictError(f"task '{title}' already exists on this board")
            task_id = new_id()
            board = dict(board)
            board["tasks"] = {**board["tasks"], task_id: {
                "id": task_id, "title": title, "description": desc, "user_id": data["user_id"],
                "status": "OPEN", "creation_time": created}}
            self.db.boards.save(board["id"], board)
        return json.dumps({"id": task_id})

    def update_task_status(self, request: str):
        data = parse(request, ("id", "status"))
        if data["status"] not in STATUSES:
            raise ValidationError(f"'status' must be one of {', '.join(STATUSES)}")
        with self.db.lock:
            board = next((b for b in self.db.boards.values() if data["id"] in b["tasks"]), None)
            if board is None:
                raise NotFoundError(f"task '{data['id']}' not found")
            self._require_open(board)
            board = dict(board)
            board["tasks"] = dict(board["tasks"])
            board["tasks"][data["id"]] = {**board["tasks"][data["id"]], "status": data["status"]}
            self.db.boards.save(board["id"], board)
        return json.dumps({"status": "success"})

    def list_boards(self, request: str) -> str:
        team_id = parse(request, ("id",))["id"]
        if self.db.teams.get(team_id) is None:
            raise NotFoundError(f"team '{team_id}' not found")
        return json.dumps([{"id": b["id"], "name": b["name"]} for b in self.db.boards.values()
                           if b["team_id"] == team_id and b["status"] == "OPEN"])

    def export_board(self, request: str) -> str:
        board = self._board(parse(request, ("id",))["id"])
        team = self.db.teams.get(board["team_id"])
        slug = re.sub(r"[^a-z0-9]+", "_", board["name"].lower()).strip("_") or "board"
        filename = f"board_{slug}_{board['id'][:8]}.txt"
        (self.db.out_dir / filename).write_text(self._render(board, team), encoding="utf-8")
        return json.dumps({"out_file": filename})

    # ---- export ka sundar view ----
    def _render(self, board, team) -> str:
        W = 64
        tasks = sorted(board["tasks"].values(), key=lambda t: t["creation_time"])
        done = sum(t["status"] == "COMPLETE" for t in tasks)
        pct = int(100 * done / len(tasks)) if tasks else 0
        bar = "█" * (pct // 10) + "░" * (10 - pct // 10)
        line = lambda s="": f"║ {s:<{W - 4}} ║"
        out = ["╔" + "═" * (W - 2) + "╗",
               line(f"PROJECT BOARD: {board['name']}"),
               line(f"Team   : {team['name']}"),
               line(f"Status : {board['status']}"),
               line(f"Created: {board['creation_time']}"),
               line(f"Closed : {board['end_time'] or '-'}"),
               line(f"About  : {board['description'] or '-'}"[:W - 4]),
               line(f"Progress: [{bar}] {pct}%  ({done}/{len(tasks)} complete)"),
               "╚" + "═" * (W - 2) + "╝", ""]
        for status, label, icon in (("OPEN", "TO DO", "○"), ("IN_PROGRESS", "IN PROGRESS", "◐"),
                                    ("COMPLETE", "DONE", "●")):
            group = [t for t in tasks if t["status"] == status]
            out.append(f"── {label} ({len(group)}) " + "─" * (W - 8 - len(label)))
            for t in group:
                user = self.db.users.get(t["user_id"])
                who = user["display_name"] if user else t["user_id"]
                out.append(f"  {icon} {t['title']}  [@{who}]")
                if t["description"]:
                    out.append(f"      {t['description']}")
                out.append(f"      created {t['creation_time']}")
            if not group:
                out.append("  (none)")
            out.append("")
        return "\n".join(out)