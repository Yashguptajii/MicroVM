import os
import sqlite3
import subprocess
import time
import signal
import stat

from pathlib import Path
from urllib.parse import quote
from uuid import UUID
from contextlib import asynccontextmanager

import requests
import requests_unixsocket

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from schemas import startdb


ASSETS = Path("/home/yashgupta/firecracker-assets")

FIRECRACKER = ASSETS / "release-files/firecracker"
KERNEL = ASSETS / "kernel/vmlinux-6.18.65"
ROOTFS = ASSETS / "rootfs/ubuntu-24.04.squashfs"

RUN_DIR = ASSETS / "run"
DB_PATH = RUN_DIR / "app.db"

RUN_DIR.mkdir(parents=True, exist_ok=True)


class VMCreateRequest(BaseModel):
    idempotency_key: UUID
    memory: int = Field(default=256, ge=128, le=512)
    cpu: int = Field(default=1, ge=1, le=2)


def connection():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


startdb(DB_PATH)

app = FastAPI()


def update_vm(vm_id, **fields):
    allowed = {
        "state",
        "socket_path",
        "firecracker_pid",
        "started_at",
        "stopped_at",
        "failure_reason",
    }

    if not fields or not set(fields).issubset(allowed):
        raise ValueError("Invalid VM update fields")

    assignments = ", ".join(
        f"{column}=?" for column in fields
    )

    values = list(fields.values())
    values.append(vm_id)

    with connection() as conn:
        conn.execute(
            f"UPDATE microvm SET {assignments} WHERE vm_id=?",
            values,
        )


def get_vm_record(vm_id):
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM microvm WHERE vm_id=?",
            (vm_id,),
        ).fetchone()

    return dict(row) if row else None


def process_exists(pid):
    if not pid:
        return False

    try:
        os.kill(pid, 0)
        return True

    except ProcessLookupError:
        return False

    except PermissionError:
        return True


def is_expected_firecracker(pid, socket_path):
    if not process_exists(pid):
        return False

    try:
        cmdline = Path(
            f"/proc/{pid}/cmdline"
        ).read_bytes().replace(b"\x00", b" ").decode(
            errors="replace"
        )

        return (
            str(FIRECRACKER) in cmdline
            and str(socket_path) in cmdline
        )

    except (OSError, ValueError):
        return False


def cleanup_firecracker(process, socket_path):
    if process is not None and process.poll() is None:
        process.terminate()

        try:
            process.wait(timeout=3)

        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

    if process is None or process.poll() is not None:
        socket_path.unlink(missing_ok=True)


def socket_url(socket_path, endpoint):
    encoded = quote(str(socket_path), safe="")
    return f"http+unix://{encoded}{endpoint}"


def firecracker_request(
    socket_path,
    endpoint,
    payload=None,
    method="PUT",
):
    url = socket_url(socket_path, endpoint)

    with requests_unixsocket.Session() as session:
        response = session.request(
            method,
            url,
            json=payload,
            timeout=5,
        )

    if method == "GET":
        if response.status_code != 200:
            raise RuntimeError(
                f"Firecracker GET failed: "
                f"{response.status_code} {response.text}"
            )

        return response.json()

    if response.status_code != 204:
        raise RuntimeError(
            f"Firecracker API error: "
            f"{response.status_code} {response.text}"
        )

    return None


def wait_for_socket(process, socket_path):
    deadline = time.monotonic() + 5

    while time.monotonic() < deadline:

        if process.poll() is not None:
            raise RuntimeError(
                "Firecracker exited before API became ready"
            )

        if socket_path.exists():
            try:
                if not stat.S_ISSOCK(
                    socket_path.stat().st_mode
                ):
                    raise RuntimeError(
                        "Expected Unix socket, found another file"
                    )

                firecracker_request(
                    socket_path,
                    "/version",
                    method="GET",
                )

                return

            except (
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout,
            ):
                pass

        time.sleep(0.02)

    raise TimeoutError(
        "Firecracker API did not become ready"
    )


def start_firecracker(vm_id, cpu, memory):
    socket_path = RUN_DIR / f"vm-{vm_id}.sock"
    log_path = RUN_DIR / f"vm-{vm_id}.log"

    if socket_path.exists():
        raise RuntimeError(
            f"Socket already exists: {socket_path}"
        )

    process = None

    try:
        with open(log_path, "ab") as log_file:

            process = subprocess.Popen(
                [
                    str(FIRECRACKER),
                    "--api-sock",
                    str(socket_path),
                ],
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )

        update_vm(
            vm_id,
            firecracker_pid=process.pid,
            socket_path=str(socket_path),
        )

        wait_for_socket(process, socket_path)

        firecracker_request(
            socket_path,
            "/machine-config",
            {
                "vcpu_count": cpu,
                "mem_size_mib": memory,
            },
        )

        firecracker_request(
            socket_path,
            "/boot-source",
            {
                "kernel_image_path": str(KERNEL),
                "boot_args": (
                    "console=ttyS0 reboot=k "
                    "panic=1 pci=off"
                ),
            },
        )

        firecracker_request(
            socket_path,
            "/drives/rootfs",
            {
                "drive_id": "rootfs",
                "path_on_host": str(ROOTFS),
                "is_root_device": True,
                "is_read_only": True,
            },
        )

        update_vm(
            vm_id,
            state="CONFIGURED",
        )

        firecracker_request(
            socket_path,
            "/actions",
            {
                "action_type": "InstanceStart",
            },
        )

        if process.poll() is not None:
            raise RuntimeError(
                "Firecracker exited during startup"
            )

        return process, socket_path

    except Exception:
        cleanup_firecracker(process, socket_path)
        raise


@app.post("/startvm", status_code=201)
def create_vm(request: VMCreateRequest):
    key = str(request.idempotency_key)

    conn = connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        cursor = conn.execute(
            """
            INSERT INTO microvm (
                idempotency_key,
                state,
                cpu,
                memory_mb
            )
            VALUES (?, 'CREATED', ?, ?)
            ON CONFLICT(idempotency_key) DO NOTHING
            """,
            (
                key,
                request.cpu,
                request.memory,
            ),
        )

        if cursor.rowcount == 0:

            existing = conn.execute(
                """
                SELECT *
                FROM microvm
                WHERE idempotency_key=?
                """,
                (key,),
            ).fetchone()

            conn.commit()

            if existing is None:
                raise RuntimeError(
                    "Idempotency record disappeared"
                )

            if (
                existing["cpu"] != request.cpu
                or existing["memory_mb"] != request.memory
            ):
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Idempotency key already used "
                        "with different parameters"
                    ),
                )

            return {
                "vm_id": existing["vm_id"],
                "state": existing["state"],
                "duplicate": True,
            }

        vm_id = cursor.lastrowid
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

    process = None
    socket_path = RUN_DIR / f"vm-{vm_id}.sock"

    try:
        update_vm(
            vm_id,
            state="BOOTING",
        )

        process, socket_path = start_firecracker(
            vm_id,
            request.cpu,
            request.memory,
        )

        update_vm(
            vm_id,
            state="RUNNING",
            started_at=time.strftime(
                "%Y-%m-%d %H:%M:%S",
                time.gmtime(),
            ),
            failure_reason=None,
        )

        return {
            "vm_id": vm_id,
            "state": "RUNNING",
            "duplicate": False,
        }

    except Exception as exc:

        if process is not None:
            cleanup_firecracker(process, socket_path)

        try:
            update_vm(
                vm_id,
                state="FAILED",
                failure_reason=str(exc),
            )

        except sqlite3.Error:
            pass

        raise HTTPException(
            status_code=500,
            detail="MicroVM creation failed",
        ) from exc


@app.get("/vm/{vm_id}")
def getvm(vm_id: int):
    vm = get_vm_record(vm_id)

    if vm is None:
        raise HTTPException(
            status_code=404,
            detail="VM not found",
        )

    if vm["state"] == "RUNNING":

        pid = vm["firecracker_pid"]
        socket_path = vm["socket_path"]

        if not pid or not socket_path:
            return vm

        if not is_expected_firecracker(pid, socket_path):

            update_vm(
                vm_id,
                state="STOPPED",
                stopped_at=time.strftime(
                    "%Y-%m-%d %H:%M:%S",
                    time.gmtime(),
                ),
            )

            vm = get_vm_record(vm_id)

    return vm


def recover_vm_records():
    with connection() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM microvm
            WHERE state IN (
                'CREATED',
                'CONFIGURED',
                'BOOTING',
                'RUNNING',
                'STOPPING'
            )
            """
        ).fetchall()

    for row in rows:
        vm = dict(row)

        vm_id = vm["vm_id"]
        pid = vm["firecracker_pid"]
        socket_path = vm["socket_path"]

        if (
            pid
            and socket_path
            and is_expected_firecracker(
                pid,
                socket_path,
            )
        ):
            continue

        if vm["state"] == "RUNNING":
            new_state = "STOPPED"
        else:
            new_state = "FAILED"

        update_vm(
            vm_id,
            state=new_state,
            failure_reason=(
                "Recovered after API restart; "
                "Firecracker process not verified"
            ) if new_state == "FAILED" else None,
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    recover_vm_records()
    yield


app.router.lifespan_context = lifespan