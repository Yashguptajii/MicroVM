import sqlite3
from pathlib import Path

db_path = Path("app.db")


def startdb(db: Path = db_path) -> None:
    conn = sqlite3.connect(db)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS microvm (
                vm_id INTEGER PRIMARY KEY AUTOINCREMENT,
                idempotency_key TEXT UNIQUE,
                state TEXT NOT NULL CHECK (
                    state IN (
                        'CREATED',
                        'CONFIGURED',
                        'BOOTING',
                        'RUNNING',
                        'STOPPING',
                        'STOPPED',
                        'FAILED',
                        'TERMINATED'
                    )
                ),
                cpu INTEGER NOT NULL,
                memory_mb INTEGER NOT NULL,
                socket_path TEXT UNIQUE,
                firecracker_pid INTEGER,
                pool_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                started_at TIMESTAMP,
                stopped_at TIMESTAMP,
                failure_reason TEXT
            );

            CREATE TABLE IF NOT EXISTS vm_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                vm_id INTEGER NOT NULL,
                event_type TEXT NOT NULL CHECK (
                    event_type IN (
                        'VM_CREATED',
                        'VM_CONFIGURED',
                        'VM_BOOTING',
                        'VM_RUNNING',
                        'VM_STOPPING',
                        'VM_STOPPED',
                        'VM_FAILED',
                        'VM_TERMINATED',
                        'POOL_ASSIGNED',
                        'POOL_RELEASED'
                    )
                ),
                event_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                details TEXT,
                FOREIGN KEY (vm_id)
                    REFERENCES microvm(vm_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS vm_pool (
                pool_id INTEGER PRIMARY KEY AUTOINCREMENT,
                pool_name TEXT NOT NULL,
                status TEXT NOT NULL CHECK (
                    status IN (
                        'READY',
                        'ALLOCATED',
                        'BOOTING',
                        'STOPPED',
                        'FAILED'
                    )
                ),
                vm_id INTEGER UNIQUE,
                allocated_at TIMESTAMP,
                released_at TIMESTAMP,
                FOREIGN KEY (vm_id)
                    REFERENCES microvm(vm_id)
                    ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS vm_snapshots (
                snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                vm_id INTEGER NOT NULL,
                snapshot_path TEXT NOT NULL,
                snapshot_type TEXT NOT NULL CHECK (
                    snapshot_type IN (
                        'FULL',
                        'DIFF'
                    )
                ),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (vm_id)
                    REFERENCES microvm(vm_id)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_vm_state
            ON microvm(state);

            CREATE INDEX IF NOT EXISTS idx_vm_idempotency
            ON microvm(idempotency_key);

            CREATE INDEX IF NOT EXISTS idx_vm_events_vm_id
            ON vm_events(vm_id);

            CREATE INDEX IF NOT EXISTS idx_pool_status
            ON vm_pool(status);

            CREATE INDEX IF NOT EXISTS idx_snapshot_vm
            ON vm_snapshots(vm_id);
            """
        )
        conn.commit()
    finally:
        conn.close()