"""
SQLite 数据库连接与表管理
"""

import sqlite3
import os
from typing import Optional

from src.database.models import ZONES, CATEGORIES, FACTIONS

DB_DIR = "data"
DB_FILENAME = "tbc_quests.db"


def _migrate_cols(cursor: sqlite3.Cursor, cols: list[tuple[str, str]]) -> None:
    """安全添加列（列已存在时跳过）"""
    for col_name, col_def in cols:
        try:
            cursor.execute(f"ALTER TABLE quests ADD COLUMN {col_name} {col_def}")
        except sqlite3.OperationalError:
            pass


def get_db_path() -> str:
    """获取数据库文件路径"""
    os.makedirs(DB_DIR, exist_ok=True)
    return os.path.join(DB_DIR, DB_FILENAME)


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """获取数据库连接"""
    path = db_path or get_db_path()
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_database(conn: sqlite3.Connection) -> None:
    """初始化数据库表结构和字典数据"""
    cursor = conn.cursor()

    # ── 区域表 ──
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS zones (
            id   INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        )
    """)
    for zid, zname in ZONES.items():
        cursor.execute(
            "INSERT OR IGNORE INTO zones (id, name) VALUES (?, ?)",
            (zid, zname),
        )

    # ── 任务类型表 ──
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id   INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        )
    """)
    for cid, cname in CATEGORIES.items():
        cursor.execute(
            "INSERT OR IGNORE INTO categories (id, name) VALUES (?, ?)",
            (cid, cname),
        )

    # ── 阵营表 ──
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS factions (
            id   INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        )
    """)
    for fid, fname in FACTIONS.items():
        cursor.execute(
            "INSERT OR IGNORE INTO factions (id, name) VALUES (?, ?)",
            (fid, fname),
        )

    # ── 任务主表 ──
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS quests (
            id             INTEGER PRIMARY KEY,
            name           TEXT NOT NULL,
            name_en        TEXT DEFAULT '',
            level          INTEGER DEFAULT 0,
            req_level      INTEGER DEFAULT 0,
            zone_id        INTEGER DEFAULT 0,
            type_id        INTEGER DEFAULT 0,
            side_id        INTEGER DEFAULT 0,
            xp             INTEGER DEFAULT 0,
            money          INTEGER DEFAULT 0,
            item_rewards   TEXT DEFAULT '',
            item_choices   TEXT DEFAULT '',
            rep_rewards    TEXT DEFAULT '',
            flags          INTEGER DEFAULT 0,
            objectives     TEXT DEFAULT '',
            description    TEXT DEFAULT '',
            progress       TEXT DEFAULT '',
            completion     TEXT DEFAULT '',
            start_npc      INTEGER,
            end_npc        INTEGER,
            prev_quest_id  INTEGER,
            next_quest_id  INTEGER,
            has_detail     INTEGER DEFAULT 0,
            zone_name      TEXT DEFAULT '',
            category_name  TEXT DEFAULT '',
            faction_name   TEXT DEFAULT '',
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── 物品表 ──
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id       INTEGER PRIMARY KEY,
            name     TEXT DEFAULT '',
            quality  INTEGER DEFAULT 0,
            icon     TEXT DEFAULT '',
            source   TEXT DEFAULT 'list'   -- list=列表页, detail=详情页
        )
    """)

    # ── 向后兼容 ──
    _migrate_cols(cursor, [
        ("objectives", "TEXT DEFAULT ''"),
        ("name_en", "TEXT DEFAULT ''"),
        ("start_npc", "INTEGER"),
        ("end_npc", "INTEGER"),
        ("prev_quest_id", "INTEGER"),
        ("next_quest_id", "INTEGER"),
    ])

    # ── 索引 ──
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_quests_zone ON quests(zone_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_quests_type ON quests(type_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_quests_side ON quests(side_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_quests_level ON quests(level)")

    conn.commit()
