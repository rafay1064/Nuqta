"""Start Nuqta: `python -m nuqta` opens the app window."""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser


def ask(url: str, method: str = "GET") -> dict | None:
    try:
        request = urllib.request.Request(url, method=method, headers={"x-nuqta": "1"})
        with urllib.request.urlopen(request, timeout=2) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def free_port(host: str, wanted: int) -> int:
    for port in (wanted, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if os.name != "nt":  # a port that was closed a moment ago is free; Windows already treats it so
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise SystemExit("No free network port was found.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="nuqta", description="Data analysis studio")
    parser.add_argument("--browser", action="store_true", help="open in the web browser instead of an app window")
    parser.add_argument("--serve", action="store_true", help="only run the server; do not open anything")
    parser.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 only on a network you trust: anyone who can reach it can run code")
    parser.add_argument("--port", type=int, default=8317)
    args = parser.parse_args()

    if sys.stdout is None:  # a windowed .exe has no console to write to
        sys.stdout = sys.stderr = open(os.devnull, "w")  # noqa: SIM115

    # Two copies would write to the same workspace, so a second start goes to the one that is open.
    running = f"http://127.0.0.1:{args.port}"
    if not args.serve and (ask(f"{running}/api/ping") or {}).get("app") == "nuqta":
        if args.browser or not (ask(f"{running}/api/front", "POST") or {}).get("shown"):
            webbrowser.open(running)
        return

    import matplotlib

    matplotlib.use("Agg")
    import uvicorn

    from .server import create_app

    port = free_port(args.host, args.port)
    url = f"http://127.0.0.1:{port}"
    public = args.host not in ("127.0.0.1", "localhost")
    window = not (args.browser or args.serve)
    app = create_app(public=public, desktop=window)
    server = uvicorn.Server(uvicorn.Config(app, host=args.host, port=port, log_level="warning"))
    if args.serve:
        print(f"Nuqta is running at {url}", flush=True)
        server.run()
        return

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise SystemExit("Nuqta could not start.")
        time.sleep(0.05)

    if window:
        try:
            import webview

            webview.settings["ALLOW_DOWNLOADS"] = True
            app.state.window = webview.create_window("Nuqta", url, width=1440, height=900, min_size=(900, 600), background_color="#EEF1F7")
            webview.start(private_mode=False)
            server.should_exit = True
            return
        except Exception as e:  # no system web view: the browser works just as well
            print(f"The app window is not available here ({e}). Opening your browser instead.", flush=True)
    webbrowser.open(url)
    print(f"Nuqta is running at {url}. Press Ctrl+C to stop.", flush=True)
    try:
        thread.join()
    except KeyboardInterrupt:
        server.should_exit = True


if __name__ == "__main__":
    main()
