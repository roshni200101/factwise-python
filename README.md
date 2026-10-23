# Team Project Planner

Implements `UserBase`, `TeamBase` and `ProjectBoardBase` as `UserService`, `TeamService` and `BoardService`.
Inputs and outputs are JSON strings. Invalid input raises `ValidationError`, `NotFoundError` or `ConflictError` (see `errors.py`).

## Run

```
pip install -r requirements.txt
python -m unittest tests.test_api -v
```

```python
from user_service import UserService

users = UserService()   # persists to db/, exports to out/
users.create_user('{"name": "alice", "display_name": "Alice"}')
```

## Design and thought process

| File | Responsibility |
|---|---|
| `storage.py` | JSON-file persistence in `db/`. Data is cached in memory so reads never touch disk. Writes are atomic (temp file + `os.replace`), so a crash cannot leave a half-written file. A name index gives O(1) duplicate checks. A lock makes read-modify-write safe. |
| `validators.py` | One place for JSON parsing, type checks and length limits. |
| `user_service.py`, `team_service.py`, `board_service.py` | Business rules only. No file handling. |
| `errors.py` | Small exception hierarchy so callers can tell bad input from missing data from conflicts. |
| `settings.py` | Minimal Django settings (paths for `db/` and `out/`). |

Choices and why:
* **Django without the ORM.** The brief requires Django and also file storage, so Django provides the project configuration and the ORM is deliberately unused.
* **Services only talk to `storage.py`.** Swapping JSON files for another store later touches one file.
* **Tasks are embedded in their board document.** Closing a board or listing its tasks needs a single lookup.
* **Team members are stored on the team** (max 50). The team admin is always a member.
* **UUIDs as ids.**

## Assumptions

* Names are **case-insensitive unique** (users, teams, boards within a team, tasks within a board). Input is trimmed and blank values are rejected.
* **Display name max is 64** on both create and update. The docstrings say 64 and 128; the stricter value keeps data consistent.
* `describe_user.description` returns the display name, since users have no separate description. `list_users` also returns `id`.
* `add_task` needs a **`board_id`**, which is missing from the base docstring. The assignee must be a member of the board's team.
* `creation_time` is optional when creating a board or task. Server time is used if it is omitted.
* The new team admin must be an existing user and is added as a member automatically.
* `add_users_to_team` is idempotent. The cap of 50 counts total members (admin included) and the request size.
* The admin cannot be removed from a team, and users with incomplete tasks cannot be removed. Removing a non-member does nothing.
* Closing a board with no tasks is allowed. Closed boards reject new tasks and status changes. A task status can move freely between OPEN, IN_PROGRESS and COMPLETE.
* `list_boards` returns only OPEN boards.
* Concurrency is handled with a process-level lock. Multi-process access is out of scope.
* `export_board` writes `out/board_<name>_<id>.txt` with a header box, a progress bar, and TO DO / IN PROGRESS / DONE sections.