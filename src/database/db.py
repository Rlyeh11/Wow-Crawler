"""SQLite 数据库连接与表管理

两套独立数据库：
  data/tbc_quests.db     — 旧 80.dvg.cn 数据
  data/nfuwow_quests.db  — 新版 nfuwow 数据
"""

import sqlite3
import os
from typing import Optional

from src.database.models import ZONES, CATEGORIES, FACTIONS

DB_DIR = "data"
OLD_DB = "tbc_quests.db"
NFUWOW_DB = "nfuwow_quests.db"


def _migrate_cols(cursor: sqlite3.Cursor, table: str, cols: list[tuple[str, str]]) -> None:
    """安全添加列（列已存在时跳过）"""
    for col_name, col_def in cols:
        try:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")
        except sqlite3.OperationalError:
            pass


def get_db_path(db_name: str = NFUWOW_DB) -> str:
    """获取数据库文件路径"""
    os.makedirs(DB_DIR, exist_ok=True)
    return os.path.join(DB_DIR, db_name)


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """获取数据库连接"""
    path = db_path or get_db_path()
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_database(conn: sqlite3.Connection, has_npcs: bool = False) -> None:
    """初始化数据库表结构和字典数据

    Args:
        conn: 数据库连接
        has_npcs: 是否包含 npcs 表（nfuwow 专属）
    """
    cursor = conn.cursor()

    # ── 区域表 ──
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS zones (
            id   INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        )
    """)
    for zid, zname in ZONES.items():
        cursor.execute("INSERT OR IGNORE INTO zones (id, name) VALUES (?, ?)", (zid, zname))

    # ── 任务类型表 ──
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id   INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        )
    """)
    for cid, cname in CATEGORIES.items():
        cursor.execute("INSERT OR IGNORE INTO categories (id, name) VALUES (?, ?)", (cid, cname))

    # ── 阵营表 ──
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS factions (
            id   INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        )
    """)
    for fid, fname in FACTIONS.items():
        cursor.execute("INSERT OR IGNORE INTO factions (id, name) VALUES (?, ?)", (fid, fname))

    # ── 物品表 ──
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id       INTEGER PRIMARY KEY,
            name     TEXT DEFAULT '',
            quality  INTEGER DEFAULT 0,
            icon     TEXT DEFAULT '',
            source   TEXT DEFAULT 'list'
        )
    """)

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
            series_ids     TEXT DEFAULT '',
            has_detail     INTEGER DEFAULT 0,
            zone_name      TEXT DEFAULT '',
            category_name  TEXT DEFAULT '',
            faction_name   TEXT DEFAULT '',
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── 向后兼容 ──
    _migrate_cols(cursor, "quests", [
        ("objectives", "TEXT DEFAULT ''"),
        ("name_en", "TEXT DEFAULT ''"),
        ("start_npc", "INTEGER"),
        ("end_npc", "INTEGER"),
        ("series_ids", "TEXT DEFAULT ''"),
    ])

    # ── NPC 表（nfuwow 专属）──
    if has_npcs:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS npcs (
                id       INTEGER PRIMARY KEY,
                name     TEXT DEFAULT '',
                name_en  TEXT DEFAULT ''
            )
        """)

    # ── 索引 ──
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_quests_zone ON quests(zone_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_quests_type ON quests(type_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_quests_side ON quests(side_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_quests_level ON quests(level)")

    conn.commit()
