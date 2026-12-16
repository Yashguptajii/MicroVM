import sqlite3
from pathlib import Path

db_path=Path("app.db")

def startdb(db: Path = db_path) -> None :
    conn=sqlite3.connect(db)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS microvm (
                vm_id INTEGER PRIMARY KEY AUTOINCREMENT,
                idem_key TEXT UNIQUE NOT NULL,
                state TEXT NOT NULL,
                cpu INTEGER NOT NULL,
                memory INTEGER NOT NULL,
                socket_path TEXT UNIQUE NOT NULL,
                firecracker_pid INTEGER NOT NULL,
                kernel_path TEXT NOT NULL,
                rootfs_path TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                started_at TIMESTAMP,
                stopped_at TIMESTAMP,
                failure_reason TEXT DEFAULT NULL     
            )
            CREATE TABLE IF NOT EXISTS vm_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                vm_id INTEGER,
                event_type TEXT,
                event_time DEFAULT CURRENT_TIMESTAMP,
                details TEXT
            )  
            CREATE TABLE IF NOT EXISTS vm_pool(
                pool_id INTEGER PRIMARY_KEY,
                vm_id INTEGER,
                status TEXT
            )
            """
        )
        
        conn.commit()
    finally:
        conn.close()