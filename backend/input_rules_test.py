import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-input-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmp}/i.db"
os.environ["STORAGE_DIR"] = f"{tmp}/storage"
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "YOUTUBE_API_KEY",
            "GROQ_API_KEY", "MISTRAL_API_KEY", "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY"):
    os.environ[key] = ""

from fastapi.testclient import TestClient

from app.main import app

with TestClient(app) as c:
    owner = c.post("/api/users", json={"name": "Owner", "role": "educator"}).json()["id"]
    code = c.post("/api/sessions", json={"owner_id": owner, "topic": "Heat pumps", "max_turns": 3}).json()["code"]
    short = c.post(f"/api/sessions/{code}/reference", data={"user_id": owner, "text": "x"})
    assert short.status_code == 400 and "10" in short.json()["detail"], short.text
    good = c.post(f"/api/sessions/{code}/reference", data={"user_id": owner, "text": "A heat pump moves heat using work."})
    assert good.status_code == 200, good.text
    fake = c.post("/api/scan", data={"user_id": owner}, files={"file": ("a.pdf", b"%PDF-1.4 garbage", "application/pdf")})
    assert fake.status_code == 400, fake.text
    odd = c.post("/api/users", json={"name": "a\u202eb\u200bc"})
    assert odd.status_code == 200 and odd.json()["name"] == "abc", odd.text
print("input rules: ok")
