"""Reproducible no-GUI launcher smoke check; only a temporary sandbox is served."""
import json
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import urllib.request

project = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="macbutler-launcher-") as root:
    process = subprocess.Popen([sys.executable, str(project / "run_app.py"), "--no-open", "--port", "0",
                               "--sandbox-root", root], cwd=project, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        line = process.stdout.readline()
        match = re.search(r"http://127\.0\.0\.1:\d+", line)
        assert match, f"No launcher URL: {line}"
        url = match.group()
        with urllib.request.urlopen(url + "/api/session", timeout=5) as response:
            assert json.load(response)["sandbox"] is True
        with urllib.request.urlopen(url, timeout=5) as response:
            assert "<title>MacButler</title>" in response.read().decode()
        print("PASS: launcher starts loopback API, serves built UI and reports sandbox mode")
    finally:
        process.send_signal(signal.SIGINT)
        stdout, stderr = process.communicate(timeout=10)
        assert process.returncode == 0, stderr
        print("PASS: Ctrl-C stops launcher cleanly")
