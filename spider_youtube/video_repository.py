import json
import os
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional


def _normalize_backend(value: str) -> str:
    v = (value or "").strip().lower()
    if v in {"mongo", "mongodb"}:
        return "mongodb"
    if v in {"sqlite", "sqlite3"}:
        return "sqlite"
    return v or "mongodb"


class VideoRepository:
    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        raise NotImplementedError

    def get_video_update_time(self, video_id: str) -> Optional[float]:
        raise NotImplementedError

    def upsert_video(self, video: Dict[str, Any]) -> None:
        raise NotImplementedError

    def count_recent(self, since_ts: float) -> int:
        raise NotImplementedError

    def list_recent(self, since_ts: float, limit: int, offset: int) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def mark_handling(self, video_id: str) -> None:
        raise NotImplementedError


class MongoVideoRepository(VideoRepository):
    def __init__(self, collection):
        self._collection = collection

    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        doc = self._collection.find_one({"video_id": video_id})
        if not doc:
            return None
        doc.pop("_id", None)
        return doc

    def get_video_update_time(self, video_id: str) -> Optional[float]:
        doc = self._collection.find_one({"video_id": video_id}, {"video_update_time": 1})
        if not doc:
            return None
        return doc.get("video_update_time")

    def upsert_video(self, video: Dict[str, Any]) -> None:
        video_id = video.get("video_id")
        if not video_id:
            return
        # 与原逻辑一致：更新时不修改 video_id 字段
        payload = dict(video)
        payload.pop("video_id", None)
        if self._collection.find_one({"video_id": video_id}):
            self._collection.update_one({"video_id": video_id}, {"$set": payload})
        else:
            self._collection.insert_one(video)

    def count_recent(self, since_ts: float) -> int:
        return int(self._collection.count_documents({"video_update_time": {"$gt": since_ts}}))

    def list_recent(self, since_ts: float, limit: int, offset: int) -> List[Dict[str, Any]]:
        cursor = (
            self._collection.find({"video_update_time": {"$gt": since_ts}})
            .sort("video_update_time", -1)
            .limit(int(limit))
            .skip(int(offset))
        )
        results: List[Dict[str, Any]] = []
        for doc in cursor:
            doc.pop("_id", None)
            results.append(doc)
        return results

    def mark_handling(self, video_id: str) -> None:
        self._collection.update_one({"video_id": video_id}, {"$set": {"has_handling": True}})


class SqliteVideoRepository(VideoRepository):
    def __init__(self, sqlite_path: str):
        os.makedirs(os.path.dirname(sqlite_path) or ".", exist_ok=True)
        self._conn = sqlite3.connect(sqlite_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS videos (
                    video_id TEXT PRIMARY KEY,
                    video_datafrom TEXT,
                    video_title TEXT,
                    video_url TEXT,
                    audio_url TEXT,
                    video_update_time REAL,
                    keywords TEXT,
                    has_handling INTEGER NOT NULL DEFAULT 0,
                    raw_json TEXT NOT NULL
                )
                """
            )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_videos_update_time ON videos(video_update_time);")
            self._conn.commit()

    def _row_to_video(self, row: sqlite3.Row) -> Dict[str, Any]:
        data = json.loads(row["raw_json"])
        data["has_handling"] = bool(row["has_handling"])
        return data

    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT raw_json, has_handling FROM videos WHERE video_id = ?",
                (video_id,),
            ).fetchone()
        if not row:
            return None
        return self._row_to_video(row)

    def get_video_update_time(self, video_id: str) -> Optional[float]:
        with self._lock:
            row = self._conn.execute(
                "SELECT video_update_time FROM videos WHERE video_id = ?",
                (video_id,),
            ).fetchone()
        if not row:
            return None
        value = row["video_update_time"]
        return float(value) if value is not None else None

    def upsert_video(self, video: Dict[str, Any]) -> None:
        video_id = video.get("video_id")
        if not video_id:
            return
        raw = json.dumps(video, ensure_ascii=False)
        video_update_time = float(video.get("video_update_time") or time.time())
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO videos (
                    video_id, video_datafrom, video_title, video_url, audio_url,
                    video_update_time, keywords, has_handling, raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    video_datafrom = excluded.video_datafrom,
                    video_title = excluded.video_title,
                    video_url = excluded.video_url,
                    audio_url = excluded.audio_url,
                    video_update_time = excluded.video_update_time,
                    keywords = excluded.keywords,
                    raw_json = excluded.raw_json,
                    has_handling = videos.has_handling
                """
                ,
                (
                    str(video_id),
                    video.get("video_datafrom"),
                    video.get("video_title"),
                    video.get("video_url"),
                    video.get("audio_url"),
                    video_update_time,
                    video.get("keywords"),
                    raw,
                ),
            )
            self._conn.commit()

    def count_recent(self, since_ts: float) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(1) AS cnt FROM videos WHERE video_update_time > ?",
                (float(since_ts),),
            ).fetchone()
        return int(row["cnt"] or 0)

    def list_recent(self, since_ts: float, limit: int, offset: int) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT raw_json, has_handling
                FROM videos
                WHERE video_update_time > ?
                ORDER BY video_update_time DESC
                LIMIT ? OFFSET ?
                """,
                (float(since_ts), int(limit), int(offset)),
            ).fetchall()
        return [self._row_to_video(r) for r in rows]

    def mark_handling(self, video_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE videos SET has_handling = 1 WHERE video_id = ?",
                (str(video_id),),
            )
            self._conn.commit()


def create_video_repository(config, mode: str) -> VideoRepository:
    backend = "mongodb"
    sqlite_path = "data/videos.sqlite3"
    if config.has_section("Storage"):
        backend = _normalize_backend(config["Storage"].get("Backend", backend))
        sqlite_path = config["Storage"].get("Sqlite_path", sqlite_path)

    if backend == "sqlite":
        return SqliteVideoRepository(sqlite_path=sqlite_path)

    # mongodb (默认)
    from pymongo import MongoClient

    path_config = config["Path"]
    try:
        kwargs = {"serverSelectionTimeoutMS": 3000}
        if mode == "test":
            client = MongoClient(host=path_config["Mongo_host_local"], port=int(path_config["Mongo_port"]), **kwargs)
        elif path_config.get("Mongo_username", None) and path_config.get("Mongo_password", None):
            client = MongoClient(
                host=path_config["Mongo_host_server"],
                port=int(path_config["Mongo_port"]),
                username=path_config["Mongo_username"],
                password=path_config["Mongo_password"],
                authSource="admin",
                authMechanism="SCRAM-SHA-256",
                **kwargs,
            )
        else:
            client = MongoClient(host=path_config["Mongo_host_server"], port=int(path_config["Mongo_port"]), **kwargs)

        client.admin.command("ping")
    except Exception as e:
        print(f"[Storage] MongoDB 不可用，回退到 sqlite: {e}")
        return SqliteVideoRepository(sqlite_path=sqlite_path)

    # 与现有代码保持一致的库/表名
    collection = client["handling_vedio"]["vedios"]
    return MongoVideoRepository(collection=collection)
