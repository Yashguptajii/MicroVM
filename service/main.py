import sqlite3
from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field
import os
import subprocess
import time
from pathlib import Path
from uuid import UUID
import requests_unixsocket
from schemas import startdb

ASSETS = Path("/home/yashgupta/firecracker-assets")
FIRECRACKER = ASSETS / "release-files/firecracker"
KERNEL = ASSETS / "kernel/vmlinux-6.18.65"
ROOTFS = ASSETS / "rootfs/ubuntu-24.04.squashfs"
RUN_DIR = ASSETS / "run"
DB_PATH = RUN_DIR / "app.db"


app = FastAPI()

class VMcreaterequest(BaseModel):
    idempotency_key: UUID
    memory:int = Field(default=256,ge=128,le=512)
    cpu:int = Field(default=1, ge=1, le=2)

async def connection():
    conn= sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
startdb(DB_PATH)

async def firecracker_request(socket_path, endpoint, payload):
    encoded_socket=str(socket_path).replace("/","%2F")
    url = f"https+unix://{encoded_socket}{endpoint}"
    response = requests_unixsocket.put(url,json=payload,timeout=5)
    if response.status_code  !=204:
        raise RuntimeError(f"Firecracker API error: {response.status_code}" f"{response.text}")

def start_firecracker(vm_id,cpu,memory):
    socket_path=RUN_DIR/f"{vm_id}.sock"
    log_path=RUN_DIR/f"{vm_id}.log"
    if socket_path.exists():
        socket_path.unlink()
    log_file=open(log_path,"")



