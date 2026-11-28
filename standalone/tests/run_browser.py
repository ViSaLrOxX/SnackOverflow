import os
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.fakes import FakeCloud
from whisperchain.server import build_server

fake = FakeCloud()
os.environ.update({"GEMINI_API_KEY": "gk", "ELEVENLABS_API_KEY": "ek", "ELEVENLABS_AGENT_ID": "agent1",
                   "GEMINI_BASE_URL": fake.url, "ELEVENLABS_BASE_URL": fake.url})
tmp = tempfile.TemporaryDirectory()
srv = build_server("127.0.0.1", 0, tmp.name)
threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
base = "http://127.0.0.1:%d" % srv.server_address[1]
here = os.path.dirname(os.path.abspath(__file__))
code = subprocess.call(["node", os.path.join(here, "browser_check.js"), base])
sys.exit(code)
