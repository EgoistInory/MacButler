"""Verify real launcher service lifetime without displaying a window.

Only GUI entry points are substituted. This does not verify Cocoa/WebKit
rendering or TCC authorization; HTTP, uvicorn and socket shutdown remain real.
"""
import _thread
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit
import urllib.request

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import run_app  # noqa: E402


def verify_service(url):
    parsed = urlsplit(url)
    assert parsed.scheme == "http" and parsed.hostname == "127.0.0.1"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url + "/api/session", timeout=5) as response:
        assert json.load(response)["sandbox"] is True
    with opener.open(url, timeout=5) as response:
        assert "<title>MacButler</title>" in response.read().decode()


def check_lifecycle(scenario):
    events, urls, timers = [], [], []
    output = io.StringIO()

    def create_window(title, url, **options):
        events.append("create")
        urls.append(url)
        verify_service(url)
        if scenario == "create-failure":
            raise RuntimeError("Simulated unavailable window backend")
        return SimpleNamespace()

    def start(**options):
        events.append("start")
        assert options["private_mode"] is True
        assert options["debug"] is False
        verify_service(urls[-1])
        if scenario == "start-failure":
            raise RuntimeError("Simulated unavailable GUI session")
        # Returning models closing the final native window.

    def open_browser(url):
        events.append("browser")
        urls.append(url)
        verify_service(url)
        # Let the actual browser-mode wait loop run before simulating Ctrl-C.
        timer = threading.Timer(.1, _thread.interrupt_main)
        timers.append(timer)
        timer.start()
        return scenario != "browser-unavailable"

    with tempfile.TemporaryDirectory(prefix="macbutler-lifecycle-") as root:
        argv = ["--sandbox-root", root, "--port", "0"]
        if scenario in {"browser-mode", "browser-unavailable"}:
            argv.append("--browser")
        webview = SimpleNamespace(create_window=create_window, start=start)
        try:
            with patch.dict(sys.modules, {"webview": webview}), \
                    patch.object(run_app.webbrowser, "open", open_browser), \
                    redirect_stdout(output):
                result = run_app.main(argv)
        finally:
            for timer in timers:
                timer.cancel()
                timer.join(timeout=2)

    assert result == 0
    expected = {
        "native-close": ["create", "start"],
        "create-failure": ["create", "browser"],
        "start-failure": ["create", "start", "browser"],
        "browser-mode": ["browser"],
        "browser-unavailable": ["browser"],
    }
    assert events == expected[scenario], (scenario, events)
    if scenario == "browser-unavailable":
        assert f"请手动打开 {urls[-1]}" in output.getvalue()
    for url in set(urls):
        parsed = urlsplit(url)
        try:
            connection = socket.create_connection((parsed.hostname, parsed.port), timeout=1)
        except ConnectionRefusedError:
            pass
        else:
            connection.close()
            raise AssertionError(f"Launcher still accepts connections after {scenario}")
    assert not any(thread.name == "MacButler-API" for thread in threading.enumerate())
    print(f"PASS: {scenario}; sandbox HTTP served, API thread stopped, listener closed")


if __name__ == "__main__":
    for mode in ("native-close", "create-failure", "start-failure", "browser-mode", "browser-unavailable"):
        check_lifecycle(mode)
