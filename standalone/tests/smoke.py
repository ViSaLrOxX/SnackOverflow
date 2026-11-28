import base64
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = []
PROCS = []


def report(name, ok, detail=""):
    RESULTS.append((name, ok))
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, ("  (" + detail + ")") if detail else ""), flush=True)


def warn(name, why):
    RESULTS.append((name, None))
    print("WARN  %s  (%s)" % (name, why), flush=True)


def skip(name, why):
    RESULTS.append((name, None))
    print("SKIP  %s  (%s)" % (name, why), flush=True)


def http(method, url, body=None, headers=None, follow=True):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=dict({"Content-Type": "application/json"}, **(headers or {})))
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=30) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def jget(method, url, body=None, headers=None):
    st, raw, _ = http(method, url, body, headers)
    return st, (json.loads(raw) if raw else None)


def start(cmd, env, cwd, port, path="/"):
    log = tempfile.NamedTemporaryFile("w+", delete=False, suffix=".log")
    p = subprocess.Popen(cmd, env=env, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    PROCS.append(p)
    for _ in range(120):
        if p.poll() is not None:
            break
        try:
            urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=2).read()
            return p, log.name
        except urllib.error.HTTPError:
            return p, log.name
        except Exception:
            time.sleep(0.5)
    return None, log.name


def stop_all():
    for p in PROCS:
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except Exception:
            pass


def base_env(**extra):
    env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "/tmp")}
    env.update(extra)
    return env


def free_port():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    n = s.getsockname()[1]
    s.close()
    return n


def read_env_file():
    out = {}
    p = os.path.join(ROOT, ".env")
    if os.path.isfile(p):
        sys.path.insert(0, ROOT)
        from whisperchain import dotenv
        out = dotenv.parse(open(p, encoding="utf-8-sig").read())
    return {k: v for k, v in out.items() if v}


def offline_phase():
    print("\n== Offline mode: no .env, no environment keys ==")
    port = free_port()
    data = tempfile.mkdtemp()
    p, log = start([sys.executable, "-m", "whisperchain", "serve", "--port", str(port), "--data", data],
                   base_env(WHISPER_NO_DOTENV="1"), ROOT, port, "/api/config")
    if not p:
        report("server starts", False, open(log).read()[-300:])
        return
    u = "http://127.0.0.1:%d" % port
    report("server starts", True)
    st, cfg = jget("GET", u + "/api/config")
    report("no provider is live without keys", st == 200 and not cfg.get("gemini") and not cfg.get("elevenlabs"))
    st, raw, _ = http("GET", u + "/")
    report("home page loads", st == 200 and b"Whisper Chain" in raw)
    st, d = jget("POST", u + "/api/sample", {})
    sid = d.get("id") if d else None
    st, doc = jget("GET", u + "/api/sessions/%s" % sid) if sid else (0, None)
    a = (doc or {}).get("analysis") or {}
    report("sample chain compares offline and finds the first change", st == 200 and a.get("engine") == "offline" and bool(a.get("points")) and bool(a.get("summary")))
    st, raw, _ = http("GET", u + "/api/sessions/%s/report" % sid)
    report("report downloads", st == 200 and len(raw) > 200)
    st, d = jget("POST", u + "/api/sessions/%s/analyze" % sid, {"engine": "gemini"})
    st2, eg = jget("GET", u + "/api/sessions/%s/egress" % sid)
    report("cloud request without consent sends nothing", st2 == 200 and eg["egress"] == [])
    print("\n== Upload scan ==")
    notice = "Copyright 2023 Harcourt Education Ltd. All rights reserved. Do not copy or distribute without written permission.\nGlaciers move slowly under their own weight."
    st, r = jget("POST", u + "/api/scan", {"filename": "notes.txt", "data": base64.b64encode(notice.encode()).decode()})
    report("copyright notice is flagged and not loaded", st == 200 and r["flagged"] and not r.get("text"))
    clean = "Tides come from the pull of the moon on the oceans. The sun adds a smaller pull."
    st, r = jget("POST", u + "/api/scan", {"filename": "n.txt", "data": base64.b64encode(clean.encode()).decode(), "session": "nope"})
    report("unknown session is a 400, not a crash", st == 400)
    st, r = jget("POST", u + "/api/scan", {"filename": "n.txt", "data": "!!not base64!!"})
    report("malformed base64 is refused", st == 400)
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="w"><w:body>' + "<w:r/>" * 5000000 + "</w:body></w:document>")
    t0 = time.time()
    st, r = jget("POST", u + "/api/scan", {"filename": "bomb.docx", "data": base64.b64encode(buf.getvalue()).decode()})
    report("document with millions of tiny tags is refused quickly", st == 400 and time.time() - t0 < 5, "%.1fs" % (time.time() - t0))
    st, r = jget("POST", u + "/api/scan", {"filename": "notes.txt", "data": base64.b64encode(clean.encode()).decode()})
    report("clean notes pass and load", st == 200 and not r["flagged"] and "Tides" in r.get("text", ""))
    longer = " ".join(["Tides come from the pull of the moon on the oceans and the sun adds a smaller pull of its own."] * 3)
    st, r = jget("POST", u + "/api/scan", {"filename": "notes.txt", "data": base64.b64encode(longer.encode()).decode()})
    web = [x for x in r.get("stages", []) if x["stage"] == "web search"]
    report("web search is skipped without consent", st == 200 and web and web[0]["done"] is False and "consent" in web[0].get("note", "").lower(), web[0].get("note", "") if web else "")
    st, raw, _ = http("POST", u + "/api/live-check", {"provider": "gemini"})
    report("key check endpoint refuses calls without the page token", st == 403)
    stop_all()
    PROCS.clear()
    shutil.rmtree(data, ignore_errors=True)


def live_phase(env_file):
    print("\n== Live mode: keys from .env ==")
    if not env_file:
        skip("live provider checks", "no .env in this zip, this is the keyless copy; copy .env.example to .env and add keys")
        return
    for prov, key in (("gemini", "GEMINI_API_KEY"), ("groq", "GROQ_API_KEY"), ("cohere", "COHERE_API_KEY"), ("openrouter", "OPENROUTER_API_KEY"),
                      ("mistral", "MISTRAL_API_KEY"), ("elevenlabs", "ELEVENLABS_API_KEY"), ("cloudflare", "CLOUDFLARE_API_TOKEN")):
        if not env_file.get(key):
            skip("%s live check" % prov, "no %s in .env" % key)
            continue
        r = subprocess.run([sys.executable, "-m", "whisperchain", "check", prov], cwd=ROOT, env=base_env(), capture_output=True, text=True, timeout=90)
        out = (r.stdout + r.stderr).strip().splitlines()
        last = out[-1] if out else ""
        for v in env_file.values():
            if len(v) > 8:
                last = last.replace(v, "***")
        if r.returncode == 0 and last.startswith("ok"):
            report("%s live check" % prov, True, last[:160])
        elif re.search(r"HTTP 4\d\d", last):
            warn("%s live check" % prov, "the provider refused the key or the account, not an app fault: " + last[:200])
        else:
            report("%s live check" % prov, False, last[:200])


def mastra_phase(env_file):
    print("\n== Mastra page ==")
    node = shutil.which("node")
    npm = shutil.which("npm")
    if not node or not npm:
        report("node and npm found", False, "install Node 22.13 or newer")
        return
    v = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    m = re.match(r"v(\d+)\.(\d+)", v)
    report("node is 22.13 or newer", bool(m) and (int(m.group(1)), int(m.group(2))) >= (22, 13), v)
    mdir = os.path.join(ROOT, "mastra")
    if not os.path.isdir(os.path.join(mdir, "node_modules")):
        r = subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=mdir, capture_output=True, text=True, timeout=600)
        report("npm install", r.returncode == 0, (r.stderr or r.stdout)[-200:] if r.returncode else "")
        if r.returncode:
            return
    else:
        skip("npm install", "node_modules already present")
    r = subprocess.run([npm, "run", "build"], cwd=mdir, capture_output=True, text=True, timeout=300)
    report("npm run build (type check and bundle)", r.returncode == 0, (r.stdout + r.stderr)[-200:] if r.returncode else "")
    api_port = free_port()
    data = tempfile.mkdtemp()
    sp, slog = start([sys.executable, "-m", "whisperchain", "serve", "--port", str(api_port), "--data", data], base_env(), ROOT, api_port, "/api/config")
    if not sp:
        report("python server for the Mastra page", False, open(slog).read()[-200:])
        return
    port = 4111
    env = base_env(PORT=str(port), WHISPER_API="http://127.0.0.1:%d" % api_port)
    mp, mlog = start([npm, "start"], env, mdir, port, "/")
    if not mp:
        report("npm start", False, open(mlog).read()[-300:])
        stop_all()
        return
    report("npm start", True)
    u = "http://127.0.0.1:%d" % port
    auth_on = bool(env_file.get("AUTH0_DOMAIN") and env_file.get("AUTH0_CLIENT_ID") and env_file.get("AUTH0_CLIENT_SECRET"))
    st, raw, hd = http("GET", u + "/", follow=False)
    if auth_on:
        loc = hd.get("Location", "")
        report("signed out visitor is sent to /login", st == 302 and loc.endswith("/login"), "%s %s" % (st, loc))
        st, raw, hd = http("GET", u + "/login", follow=False)
        loc = hd.get("Location", "")
        ok = st == 302 and loc.startswith("https://%s/authorize" % env_file["AUTH0_DOMAIN"]) and env_file["AUTH0_CLIENT_ID"] in loc \
            and "localhost%3A4111%2Fcallback" in loc and "state=" in loc and "nonce=" in loc
        report("login redirects to Auth0 with the right client and callback", ok)
        try:
            st2, raw2, hd2 = http("GET", loc, follow=False)
            where = hd2.get("Location", "")
            report("Auth0 accepts the request and sends you to its login page", st2 == 302 and "/u/login" in where, "HTTP %d %s" % (st2, urllib.parse.urlparse(where).path if where else ""))
        except Exception as e:
            report("Auth0 accepts the authorize request", False, type(e).__name__)
        st, raw, _ = http("GET", u + "/callback?code=x&state=bad", follow=False)
        report("callback with a bad state is refused", st in (400, 401, 403))
        skip("full Auth0 sign in with a real account", "needs a person to type a password in a browser, not automated")
    else:
        skip("Auth0 login path", "no AUTH0 values in .env")
        st, raw, _ = http("GET", u + "/")
        report("Mastra page loads in local mode", st == 200 and b"<html" in raw.lower())
        st, raw, _ = http("GET", u + "/app.js")
        report("page bundle is served", st == 200 and len(raw) > 1000)
    stop_all()
    PROCS.clear()
    shutil.rmtree(data, ignore_errors=True)


def storage_phase(env_file):
    print("\n== Storage: optional Tiger Cloud ==")
    if not env_file.get("TIGER_DATABASE_URL"):
        skip("tiger storage check", "no TIGER_DATABASE_URL in .env, SQLite is used")
        return
    r = subprocess.run([sys.executable, "-m", "whisperchain", "check-storage"], cwd=ROOT, env=base_env(TIGER_DATABASE_URL=env_file["TIGER_DATABASE_URL"]), capture_output=True, text=True, timeout=120)
    out = (r.stdout + r.stderr).strip().splitlines()
    last = out[-1] if out else ""
    for v in env_file.values():
        if len(v) > 8:
            last = last.replace(v, "***")
    if r.returncode == 0 and last.startswith("ok"):
        report("tiger storage check", True, last[:160])
    elif "psycopg is not installed" in last:
        warn("tiger storage check", last[:200])
    else:
        report("tiger storage check", False, last[:200])


def main():
    env_file = read_env_file()
    only = sys.argv[1:]
    try:
        if not only or "offline" in only:
            offline_phase()
        if not only or "live" in only:
            live_phase(env_file)
        if not only or "storage" in only:
            storage_phase(env_file)
        if not only or "mastra" in only:
            mastra_phase(env_file)
    finally:
        stop_all()
    fails = [n for n, ok in RESULTS if ok is False]
    skips = [n for n, ok in RESULTS if ok is None]
    print("\n%d passed, %d failed, %d skipped" % (sum(1 for _, ok in RESULTS if ok), len(fails), len(skips)))
    if fails:
        print("SMOKE FAIL: " + "; ".join(fails))
        sys.exit(1)
    print("SMOKE PASS" + (" (with skipped checks listed above)" if skips else ""))


if __name__ == "__main__":
    main()
