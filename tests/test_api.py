import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from board_service import BoardService
from errors import ConflictError, NotFoundError, ValidationError
from storage import Storage
from team_service import TeamService
from user_service import UserService


def J(**kw):
    return json.dumps(kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.st = Storage(Path(self.tmp) / "db", Path(self.tmp) / "out")
        self.users = UserService(self.st)
        self.teams = TeamService(self.st)
        self.boards = BoardService(self.st)
        self.addCleanup(shutil.rmtree, self.tmp)

    def user(self, name="alice"):
        return json.loads(self.users.create_user(J(name=name, display_name=name.title())))["id"]

    def team(self, admin=None, name="core"):
        admin = admin or self.user()
        return json.loads(self.teams.create_team(J(name=name, description="d", admin=admin)))["id"]

    def board(self, team_id, name="sprint1"):
        return json.loads(self.boards.create_board(J(name=name, description="", team_id=team_id)))["id"]


class UserTests(Base):
    def test_create_and_unique(self):
        self.user("bob")
        with self.assertRaises(ConflictError):
            self.user("BOB")

    def test_limits_and_bad_input(self):
        bad_inputs = (
            "{", "[]", J(name="x"), J(name="", display_name="x"),
            J(name="a" * 65, display_name="x"), J(name="a", display_name="x" * 65),
            J(name=1, display_name="x"),
        )
        for bad in bad_inputs:
            with self.assertRaises(ValidationError):
                self.users.create_user(bad)
        self.users.create_user(J(name="a" * 64, display_name="x" * 64))

    def test_update_rules(self):
        uid = self.user("bob")
        self.users.update_user(J(id=uid, user={"name": "bob", "display_name": "Bobby"}))
        self.assertEqual(json.loads(self.users.describe_user(J(id=uid)))["display_name"], "Bobby")
        with self.assertRaises(ValidationError):
            self.users.update_user(J(id=uid, user={"name": "robert"}))
        with self.assertRaises(NotFoundError):
            self.users.describe_user(J(id="nope"))

    def test_persistence_survives_restart(self):
        uid = self.user("bob")
        again = UserService(Storage(Path(self.tmp) / "db", Path(self.tmp) / "out"))
        self.assertEqual(json.loads(again.describe_user(J(id=uid)))["name"], "bob")


class TeamTests(Base):
    def test_create_requires_admin_and_unique_name(self):
        with self.assertRaises(NotFoundError):
            self.teams.create_team(J(name="t", description="", admin="ghost"))
        self.team()
        with self.assertRaises(ConflictError):
            self.team(admin=self.user("zed"), name="CORE")

    def test_members_add_remove_cap(self):
        tid = self.team()
        ids = [self.user(f"u{i}") for i in range(60)]
        self.teams.add_users_to_team(J(id=tid, users=ids[:10]))
        self.teams.add_users_to_team(J(id=tid, users=ids[:10]))  # dobara add: safe
        self.assertEqual(len(json.loads(self.teams.list_team_users(J(id=tid)))), 11)
        with self.assertRaises(ValidationError):
            self.teams.add_users_to_team(J(id=tid, users=ids[:51]))
        with self.assertRaises(ValidationError):
            self.teams.add_users_to_team(J(id=tid, users=ids[10:55]))  # 11 + 45 > 50
        with self.assertRaises(NotFoundError):
            self.teams.add_users_to_team(J(id=tid, users=["ghost"]))
        self.teams.remove_users_from_team(J(id=tid, users=ids[:5]))
        self.assertEqual(len(json.loads(self.teams.list_team_users(J(id=tid)))), 6)

    def test_cannot_remove_admin_or_busy_user(self):
        admin = self.user()
        tid = self.team(admin)
        member = self.user("m")
        self.teams.add_users_to_team(J(id=tid, users=[member]))
        with self.assertRaises(ValidationError):
            self.teams.remove_users_from_team(J(id=tid, users=[admin]))
        bid = self.board(tid)
        self.boards.add_task(J(board_id=bid, title="t", description="", user_id=member))
        with self.assertRaises(ConflictError):
            self.teams.remove_users_from_team(J(id=tid, users=[member]))

    def test_update_team_and_user_teams(self):
        admin = self.user()
        tid = self.team(admin)
        other = self.user("o")
        self.teams.update_team(J(id=tid, team={"name": "new", "admin": other}))
        info = json.loads(self.teams.describe_team(J(id=tid)))
        self.assertEqual((info["name"], info["admin"]), ("new", other))
        self.assertEqual(len(json.loads(self.users.get_user_teams(J(id=other)))), 1)
        with self.assertRaises(ValidationError):
            self.teams.update_team(J(id=tid, team={"name": "n" * 65}))


class BoardTests(Base):
    def setUp(self):
        super().setUp()
        self.admin = self.user()
        self.tid = self.team(self.admin)
        self.bid = self.board(self.tid)

    def task(self, title="t1", user=None):
        req = J(board_id=self.bid, title=title, description="x", user_id=user or self.admin)
        return json.loads(self.boards.add_task(req))["id"]

    def test_board_unique_per_team_only(self):
        with self.assertRaises(ConflictError):
            self.board(self.tid)
        self.board(self.team(self.user("z"), name="other"))  # same naam, doosri team: theek

    def test_task_rules(self):
        self.task()
        with self.assertRaises(ConflictError):
            self.task()
        with self.assertRaises(ValidationError):
            self.task("t2", user=self.user("outsider"))
        with self.assertRaises(ValidationError):
            self.boards.add_task(J(board_id=self.bid, title="x" * 65,
                                   description="", user_id=self.admin))

    def test_close_flow(self):
        tid = self.task()
        with self.assertRaises(ConflictError):
            self.boards.close_board(J(id=self.bid))
        with self.assertRaises(ValidationError):
            self.boards.update_task_status(J(id=tid, status="DONE"))
        self.boards.update_task_status(J(id=tid, status="IN_PROGRESS"))
        self.boards.update_task_status(J(id=tid, status="COMPLETE"))
        self.boards.close_board(J(id=self.bid))
        self.assertEqual(json.loads(self.boards.list_boards(J(id=self.tid))), [])
        with self.assertRaises(ConflictError):
            self.task("late")
        with self.assertRaises(ConflictError):
            self.boards.update_task_status(J(id=tid, status="OPEN"))
        with self.assertRaises(NotFoundError):
            self.boards.update_task_status(J(id="ghost", status="OPEN"))

    def test_list_boards_and_export(self):
        a = self.task("a")
        self.task("b")
        self.boards.update_task_status(J(id=a, status="COMPLETE"))
        self.assertEqual(len(json.loads(self.boards.list_boards(J(id=self.tid)))), 1)
        name = json.loads(self.boards.export_board(J(id=self.bid)))["out_file"]
        content = (self.st.out_dir / name).read_text(encoding="utf-8")
        self.assertIn("50%", content)
        self.assertIn("DONE (1)", content)


if __name__ == "__main__":
    unittest.main()