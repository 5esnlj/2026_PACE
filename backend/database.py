"""SQLite 저장소. SQL은 모두 파라미터 바인딩을 사용하고 연결마다 foreign_keys를 켠다."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .seed import PUBLIC_OUTLINE_IDS, load_seed

SCHEMA = """
CREATE TABLE IF NOT EXISTS teams (id INTEGER PRIMARY KEY, team_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outlines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  team_id INTEGER NOT NULL REFERENCES teams(id),
  content_json TEXT NOT NULL,
  is_public INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS evaluations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  outline_id INTEGER NOT NULL REFERENCES outlines(id),
  origin TEXT NOT NULL,
  result_json TEXT NOT NULL,
  analysis_json TEXT,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  team_id INTEGER NOT NULL REFERENCES teams(id),
  lesson INTEGER NOT NULL,
  mode TEXT NOT NULL,
  evaluation_id INTEGER REFERENCES evaluations(id),
  feedback_id TEXT,
  target_outline_id INTEGER REFERENCES outlines(id),
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  origin TEXT NOT NULL,
  created_at TEXT NOT NULL,
  verdict TEXT);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _loads(text):
    return json.loads(text)


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)

    @contextmanager
    def tx(self):
        """한 트랜잭션. 예외가 나면 전부 롤백한다."""
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # --- 초기화 ---
    def init(self) -> None:
        """DB가 비어 있을 때만 시드를 넣는다. 재시작해도 기존 활동은 보존된다."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.tx() as c:
            c.executescript(SCHEMA)
            # 이전 버전 DB에는 내부 판정 칸이 없으므로 추가한다.
            if "verdict" not in {r["name"] for r in c.execute("PRAGMA table_info(messages)")}:
                c.execute("ALTER TABLE messages ADD COLUMN verdict TEXT")
            if c.execute("SELECT COUNT(*) FROM teams").fetchone()[0] == 0:
                self._seed(c)

    def reset(self) -> None:
        """시드로 복원한다. 한 트랜잭션이라 실패하면 기존 DB가 유지된다."""
        with self.tx() as c:
            for table in ("messages", "evaluations", "outlines", "teams"):
                c.execute(f"DELETE FROM {table}")
            c.execute("DELETE FROM sqlite_sequence")
            self._seed(c)

    def _seed(self, c) -> None:
        for item in load_seed()["teams"]:
            tid = item["team"]["team_id"]
            c.execute("INSERT INTO teams (id, team_json) VALUES (?, ?)", (tid, _dumps(item["team"])))
            c.execute(
                "INSERT INTO outlines (id, team_id, content_json, is_public) VALUES (?, ?, ?, ?)",
                (item["outline_id"], tid, _dumps(item["outline"]), int(item["outline_id"] in PUBLIC_OUTLINE_IDS)),
            )
            ev = item["evaluation"]
            if ev:
                c.execute(
                    "INSERT INTO evaluations (id, outline_id, origin, result_json, analysis_json, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (ev["evaluation_id"], ev["outline_id"], ev["origin"], _dumps(ev["result"]), None, now()),
                )

    # --- 조회 ---
    def get_team(self, team_id: int):
        with self.tx() as c:
            row = c.execute("SELECT team_json FROM teams WHERE id = ?", (team_id,)).fetchone()
        return _loads(row[0]) if row else None

    def team_ids(self) -> list:
        with self.tx() as c:
            return [r[0] for r in c.execute("SELECT id FROM teams ORDER BY id")]

    def latest_outline(self, team_id: int):
        """(outline_id, outline). 모둠의 가장 최근 개요."""
        with self.tx() as c:
            row = c.execute(
                "SELECT id, content_json FROM outlines WHERE team_id = ? ORDER BY id DESC LIMIT 1", (team_id,)
            ).fetchone()
        return (row[0], _loads(row[1])) if row else (None, None)

    @staticmethod
    def _evaluation(row):
        return {
            "evaluation_id": row["id"],
            "outline_id": row["outline_id"],
            "origin": row["origin"],
            "result": _loads(row["result_json"]),
        }

    def latest_evaluation(self, team_id: int):
        """모둠에서 성공적으로 저장된 가장 최근 평가."""
        with self.tx() as c:
            row = c.execute(
                "SELECT e.* FROM evaluations e JOIN outlines o ON o.id = e.outline_id"
                " WHERE o.team_id = ? ORDER BY e.id DESC LIMIT 1",
                (team_id,),
            ).fetchone()
        return self._evaluation(row) if row else None

    def get_evaluation(self, evaluation_id: int):
        """(team_id, evaluation) 또는 (None, None)."""
        with self.tx() as c:
            row = c.execute(
                "SELECT e.*, o.team_id AS team_id FROM evaluations e JOIN outlines o ON o.id = e.outline_id"
                " WHERE e.id = ?",
                (evaluation_id,),
            ).fetchone()
        return (row["team_id"], self._evaluation(row)) if row else (None, None)

    def get_outline(self, outline_id: int):
        """{'outline_id','team_id','outline','is_public'} 또는 None."""
        with self.tx() as c:
            row = c.execute(
                "SELECT id, team_id, content_json, is_public FROM outlines WHERE id = ?", (outline_id,)
            ).fetchone()
        if not row:
            return None
        return {
            "outline_id": row["id"],
            "team_id": row["team_id"],
            "outline": _loads(row["content_json"]),
            "is_public": bool(row["is_public"]),
        }

    def public_target(self, exclude_team: int):
        """다른 모둠이 공개한 개요 중 첫 번째를 Target 형식으로 반환한다."""
        with self.tx() as c:
            row = c.execute(
                "SELECT id FROM outlines WHERE is_public = 1 AND team_id != ? ORDER BY id LIMIT 1", (exclude_team,)
            ).fetchone()
        if not row:
            return None
        found = self.get_outline(row[0])
        return {k: found[k] for k in ("outline_id", "team_id", "outline")}

    def messages(self, team_id, lesson, evaluation_id=None, target_outline_id=None, mode=None, limit=None):
        """Message 목록(시간순). 조건을 주면 해당 맥락만, limit을 주면 최근 limit개만 조회한다."""
        where = "team_id = ? AND lesson = ?"
        args = [team_id, lesson]
        for col, val in (("evaluation_id", evaluation_id), ("target_outline_id", target_outline_id), ("mode", mode)):
            if val is not None:
                where += f" AND {col} = ?"
                args.append(val)
        sql = f"SELECT id, role, content, origin FROM messages WHERE {where} ORDER BY id DESC"
        if limit:
            sql += " LIMIT ?"
            args.append(limit)
        with self.tx() as c:
            rows = c.execute(sql, args).fetchall()
        return [{k: r[k] for k in ("role", "content", "origin")} for r in reversed(rows)]
    def activity(self, team_id: int, lesson: int):
        """대시보드용 (학생 발화 수, 최근 활동 origin 후보 목록)."""
        with self.tx() as c:
            turns = c.execute(
                "SELECT COUNT(*) FROM messages WHERE team_id = ? AND lesson = ? AND role = 'user'",
                (team_id, lesson),
            ).fetchone()[0]
            last = c.execute(
                "SELECT origin, created_at FROM messages WHERE team_id = ? AND lesson = ?"
                " ORDER BY id DESC LIMIT 1",
                (team_id, lesson),
            ).fetchone()
        return turns, (dict(last) if last else None)

    def evaluation_time(self, evaluation_id: int):
        with self.tx() as c:
            row = c.execute("SELECT created_at FROM evaluations WHERE id = ?", (evaluation_id,)).fetchone()
        return row[0] if row else None

    # --- 저장 ---
    def save_evaluation(self, team_id: int, outline: dict, origin: str, result: dict, analysis: dict):
        """개요와 평가를 한 트랜잭션으로 저장한다. (evaluation_id, outline_id) 반환.

        최신 개요와 같고 아직 평가가 없으면 그 개요에 연결하고, 아니면 새 개요를 저장한다.
        """
        with self.tx() as c:
            row = c.execute(
                "SELECT id, content_json FROM outlines WHERE team_id = ? ORDER BY id DESC LIMIT 1", (team_id,)
            ).fetchone()
            outline_id = None
            if row and _loads(row["content_json"]) == outline:
                has_eval = c.execute("SELECT 1 FROM evaluations WHERE outline_id = ?", (row["id"],)).fetchone()
                if not has_eval:
                    outline_id = row["id"]
            if outline_id is None:
                outline_id = c.execute(
                    "INSERT INTO outlines (team_id, content_json, is_public) VALUES (?, ?, 0)",
                    (team_id, _dumps(outline)),
                ).lastrowid
            evaluation_id = c.execute(
                "INSERT INTO evaluations (outline_id, origin, result_json, analysis_json, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (outline_id, origin, _dumps(result), _dumps(analysis), now()),
            ).lastrowid
        return evaluation_id, outline_id

    def save_chat_pair(self, base: dict, user_text: str, reply: str, origin: str, verdict=None) -> None:
        """학생 메시지와 거부기 답변을 한 트랜잭션으로 저장한다. verdict는 학생 메시지에 대한 내부 판정이다."""
        cols = ("team_id", "lesson", "mode", "evaluation_id", "feedback_id", "target_outline_id")
        with self.tx() as c:
            for role, text, v in (("user", user_text, verdict), ("assistant", reply, None)):
                self._insert_message(c, [base.get(k) for k in cols], role, text, origin, v)

    @staticmethod
    def _insert_message(c, context_values, role, text, origin, verdict=None):
        c.execute(
            "INSERT INTO messages (team_id, lesson, mode, evaluation_id, feedback_id, target_outline_id,"
            " role, content, origin, created_at, verdict) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [*context_values, role, text, origin, now(), verdict],
        )

    # --- 내부 판정 조회 (API 응답에는 쓰지 않는다) ---
    def evaluation_verdicts(self, evaluation_id: int) -> dict:
        """{feedback_id: '타당'|'보완'|'재검토'}. 판정이 없으면 빈 dict."""
        with self.tx() as c:
            row = c.execute("SELECT analysis_json FROM evaluations WHERE id = ?", (evaluation_id,)).fetchone()
        analysis = _loads(row[0]) if row and row[0] else {}
        return analysis.get("verdicts") or {}

    def recent_verdicts(self, team_id, lesson, evaluation_id=None, feedback_id=None, target_outline_id=None,
                        mode=None, limit=3) -> list:
        """해당 대화에서 학생 메시지의 최근 내부 판정(시간순, 판정 없는 메시지는 None)."""
        where = "team_id = ? AND lesson = ? AND role = 'user'"
        args = [team_id, lesson]
        for col, val in (("evaluation_id", evaluation_id), ("feedback_id", feedback_id),
                         ("target_outline_id", target_outline_id), ("mode", mode)):
            if val is not None:
                where += f" AND {col} = ?"
                args.append(val)
        with self.tx() as c:
            rows = c.execute(f"SELECT verdict FROM messages WHERE {where} ORDER BY id DESC LIMIT ?",
                             [*args, limit]).fetchall()
        return [r[0] for r in reversed(rows)]


