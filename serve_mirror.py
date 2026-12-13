import argparse
import errno
import hashlib
import json
import msvcrt
import os
import secrets
import tempfile
import time
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener


WEB_ROOT = Path(__file__).resolve().parent
project_id = hashlib.sha256(os.fsencode(os.path.normcase(WEB_ROOT))).hexdigest()[:16]
STATE_DIR = Path(tempfile.gettempdir()) / f"h5mirror-{project_id}"
STATE_FILE = STATE_DIR / "server.json"
STOP_PATH = "/__mirror/stop"
TOKEN_HEADER = "X-Mirror-Stop-Token"


class MirrorHandler(SimpleHTTPRequestHandler):
    def do_POST(self):
        token = self.headers.get(TOKEN_HEADER, "")
        if self.path != STOP_PATH or token != self.server.stop_token:
            self.send_error(404)
            return

        self.send_response(204)
        self.end_headers()
        self.server.shutdown()


def read_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def start():
    STATE_DIR.mkdir(exist_ok=True)
    with (STATE_DIR / "server.lock").open("ab") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            if error.errno != errno.EACCES:
                raise
            state = read_state()
            if state:
                print(f"Mirror demo is already running at {state['url']}")
                webbrowser.open(state["url"])
            else:
                print("Mirror demo is starting or stopping. Try again shortly.")
            return 0

        handler = partial(MirrorHandler, directory=str(WEB_ROOT))
        try:
            with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
                url = f"http://127.0.0.1:{server.server_port}/"
                server.stop_token = secrets.token_hex(32)
                pending_state = STATE_FILE.with_suffix(".tmp")
                pending_state.write_text(
                    json.dumps({"url": url, "token": server.stop_token}), encoding="utf-8"
                )
                pending_state.replace(STATE_FILE)
                print(f"Mirror demo: {url}", flush=True)
                print("Keep this window open. Run stop-demo.cmd or press Ctrl+C to stop.", flush=True)
                webbrowser.open(url)
                server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            STATE_FILE.unlink(missing_ok=True)
        print("Mirror demo stopped.")
        return 0


def stop():
    state = read_state()
    if not state:
        print("Mirror demo is not running.")
        return 0

    request = Request(
        state["url"].rstrip("/") + STOP_PATH,
        headers={TOKEN_HEADER: state["token"]},
        method="POST",
    )
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=3) as response:
            if response.status != 204:
                print("The server did not acknowledge the stop request.")
                return 1
    except (URLError, TimeoutError):
        # A server can disappear between reading its state and sending the request.
        if read_state() != state:
            print("Mirror demo has already stopped.")
            return 0
        print("The previous mirror server could not be reached. Start it again with start-demo.cmd.")
        return 1

    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        if read_state() != state:
            print("Mirror demo stopped and its port was released.")
            return 0
        time.sleep(0.05)

    print("Stop requested, but the port closure could not be confirmed.")
    return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("start", "stop"))
    args = parser.parse_args()
    raise SystemExit(start() if args.action == "start" else stop())
