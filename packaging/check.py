"""Start the packaged app and use every kind of feature once, so a missing library is found before anyone installs it.

    python packaging/check.py dist/Nuqta/Nuqta
"""

import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid


def main(program: str) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        app = subprocess.Popen([program, "--serve", "--port", str(port)], env={**os.environ, "NUQTA_HOME": home})
        try:
            use(base, app)
        finally:
            app.terminate()
            app.wait(20)


def use(base: str, app: subprocess.Popen) -> None:
    def call(path: str, body=None, kind="application/json"):
        data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
        request = urllib.request.Request(base + path, data=data, headers={"x-nuqta": "1", "content-type": kind})
        try:
            with urllib.request.urlopen(request, timeout=120) as r:
                raw = r.read()
                return json.loads(raw) if "json" in r.headers.get("content-type", "") else raw
        except urllib.error.HTTPError as e:
            raise SystemExit(f"FAILED {path}: {e.read().decode(errors='replace')[:600]}") from None

    def upload(name: str, content: bytes):
        edge = uuid.uuid4().hex
        body = f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + content + f"\r\n--{edge}--\r\n".encode()
        return call("/api/upload", body, f"multipart/form-data; boundary={edge}")

    for _ in range(240):  # the first start on a slow computer takes a while
        if app.poll() is not None:
            raise SystemExit(f"FAILED: the app stopped by itself (code {app.returncode})")
        try:
            call("/api/ping")
            break
        except (urllib.error.URLError, OSError):
            time.sleep(0.5)
    else:
        raise SystemExit("FAILED: the app did not start")
    assert b"<div id=\"root\">" in call("/"), "the interface is missing"
    boot = call("/api/boot")
    table = call("/api/sample", {"id": "orders"})["tables"][0]
    at = f"/api/tables/{table['id']}"

    done = []
    while (fix := call(f"{at}/fix_next", {"done": done}))["id"]:
        done.append(fix["id"])
    print(f"  fixed {len(done)} problems")

    for idea in call(f"{at}/suggest")["charts"]:
        call(f"{at}/chart", {"type": idea["type"], "params": idea["params"]})
    print("  drew the suggested charts")
    for kind in ("png", "jpg", "svg", "pdf"):
        call(call(f"{at}/chart/export", {"type": "bar", "params": {"x": "City"}, "format": kind})["url"])

    numbers = ["Unit Price", "Quantity", "Rating"]
    for study, params in {
        "describe": {"columns": numbers}, "compare": {"value": "Unit Price", "group": "City"}, "correlation": {"columns": numbers},
        "drivers": {"target": "Unit Price", "features": ["Category", "Quantity"]}, "segments": {"columns": numbers}, "forecast": {"date": "Order Date", "period": "MS", "ahead": 3},
    }.items():
        fields = {f["name"] for f in next(s for s in boot["studies"] if s["id"] == study)["fields"]}
        missing = set(params) - fields
        if missing:
            raise SystemExit(f"FAILED: check.py uses fields that {study} does not have: {missing} (it has {fields})")
        call(f"{at}/study", {"id": study, "params": params})
    print("  answered 6 questions")

    call("/api/sql", {"query": f"SELECT City, count(*) AS n FROM {table['var']} GROUP BY City"})
    out = call(f"{at}/python", {"code": "import scipy.stats, sklearn.linear_model, statistics\nprint(len(df))\ndf.plot()"})
    if out["error"] or not out["figures"]:
        raise SystemExit(f"FAILED: Python page: {out['error']}")
    print("  ran SQL and Python")

    for form in [f["id"] for f in boot["formats"]] + ["py", "ipynb", "report"]:
        made = call(f"{at}/export", {"format": form})
        content = call(made["url"])
        if form in ("csv", "xlsx", "tsv", "jsonl", "parquet", "feather", "sqlite", "dta", "html"):
            reply = upload(made["name"], content if isinstance(content, bytes) else json.dumps(content).encode())
            if reply.get("choose"):
                call("/api/open", {"token": reply["choose"]["token"], "choices": reply["choose"]["choices"][:1]})
    print("  saved every format and opened it again")
    print("The packaged app works.")


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
    main(sys.argv[1])
