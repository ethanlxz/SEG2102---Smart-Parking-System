"""Run a private, disposable MongoDB standalone with authentication on loopback."""
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import AutoReconnect

from .database import configure


@contextmanager
def local_lab(executable):
    binary = shutil.which(str(executable))
    if not binary:
        raise SystemExit("MongoDB Community Server is required. Pass --mongod with the path to mongod.")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="seg2102-parking-") as directory, ExitStack() as clients:
        log = Path(directory) / "server.log"
        process = subprocess.Popen(
            [binary, "--dbpath", directory, "--bind_ip", "127.0.0.1", "--port", str(port),
             "--auth", "--logpath", str(log), "--wiredTigerCacheSizeGB", "0.25"],
            stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        admin = None
        try:
            for _ in range(300):
                if process.poll() is not None:
                    raise RuntimeError("Private MongoDB failed to start. " + (log.read_text()[-1000:] if log.exists() else ""))
                if log.exists() and "Waiting for connections" in log.read_text(errors="replace"):
                    break
                time.sleep(.1)
            else:
                raise TimeoutError("MongoDB startup exceeded 30 seconds.")

            def connect(**options):
                return clients.enter_context(MongoClient("127.0.0.1", port, maxPoolSize=1,
                    retryWrites=False, serverSelectionTimeoutMS=5000, **options))

            passwords = {name: secrets.token_urlsafe(24) for name in ("setup", "gateway", "display")}
            connect().admin.command("createUser", "setup", pwd=passwords["setup"], roles=["root"])
            admin = connect(username="setup", password=passwords["setup"], authSource="admin")
            db = admin.parking_lab
            configure(db, passwords)
            gateway, display = (connect(username=name, password=passwords[name],
                                        authSource=db.name)[db.name] for name in ("gateway", "display"))
            yield db, gateway, display, process.pid
        finally:
            if admin is not None and process.poll() is None:
                try:
                    admin.admin.command("shutdown", force=True, timeoutSecs=1)
                except AutoReconnect:
                    pass
            if process.poll() is None:
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    process.wait(timeout=10)

