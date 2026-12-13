"""Run from the project root. Requires Chrome and the Node playwright package."""
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn

root = Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0, str(root))
with tempfile.TemporaryDirectory(dir=".venv") as temp:
    os.environ["DATABASE_URL"] = "sqlite:///" + (Path(temp).absolute() / "test.db").as_posix()
    os.environ.pop("GRID_OPERATOR_KEY", None)
    os.environ["FEATHERLESS_API_KEY"] = ""
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        os.environ["TEST_PORT"] = str(sock.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config("backend.main:app", log_level="warning"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        worker.start()
        try:
            for _ in range(150):
                if server.started:
                    break
                time.sleep(.2)
            else:
                raise RuntimeError("Test server failed to start")
            subprocess.run(["node", "frontend-tests/workspace.cjs"], check=True)
        finally:
            server.should_exit = True
            worker.join()
