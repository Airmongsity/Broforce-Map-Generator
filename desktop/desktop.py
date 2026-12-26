"""Private entry point for the Windows desktop host, using the shared API."""
import os
from pathlib import Path
import sys
import threading
from http.server import ThreadingHTTPServer
from secrets import token_urlsafe

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))
os.environ["OPENBLAS_NUM_THREADS"] = "1"

from brogen import backend
from phase11.server import Local
from host import mutex
from level_store import Library


def main():
    if not __debug__:
        raise RuntimeError("Generation checks must be enabled")
    backend.use_workspace(os.environ["BROGEN_WORKSPACE"])
    Local.backend = Library(backend, APP.parent / "Levels")
    # The job and the GUI share a lifetime. Also close on EOF if the host crashes.
    with ThreadingHTTPServer(("127.0.0.1", 0), Local) as server:
        server.address = "127.0.0.1:" + str(server.server_port)
        server.token = token_urlsafe(32)
        server.desktop = True

        def watch_parent():
            try:
                os.read(sys.stdin.fileno(), 1)
            finally:
                server.shutdown()

        threading.Thread(target=watch_parent, daemon=True).start()
        print("http://" + server.address + "/", flush=True)
        server.serve_forever(poll_interval=0.15)
    # A title-bar close may arrive in the middle of writing an export.
    with mutex:
        pass


if __name__ == "__main__":
    main()
