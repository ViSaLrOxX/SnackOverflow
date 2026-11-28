import json
import os
import time
import urllib.request

from . import analysis

_down_until = 0.0
_stats = {"remote": 0, "local": 0}


def url():
    return os.environ.get("WHISPER_ENGINE_URL", "").rstrip("/")


def stats():
    return dict(_stats, url=url() or None)


def _call(path, body):
    global _down_until
    base = url()
    if not base or time.time() < _down_until:
        return None
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=4) as r:
            out = json.loads(r.read())
    except Exception:
        _down_until = time.time() + 20
        return None
    if isinstance(out, dict) and out.get("error"):
        return None
    return out


def judge(point, text, reference=""):
    out = _call("/engine/judge", {"point": point, "text": text, "reference": reference})
    if out is not None:
        _stats["remote"] += 1
        return out
    _stats["local"] += 1
    return analysis.judge(point, text, reference)


def analyze_offline(points, transcripts, paraphrase=None):
    if not paraphrase:
        out = _call("/engine/analyze", {"points": points, "transcripts": transcripts})
        if out is not None:
            _stats["remote"] += 1
            return out
    _stats["local"] += 1
    return analysis.analyze_offline(points, transcripts, paraphrase)


def interview_feedback(question, text, kind):
    out = _call("/engine/interview", {"question": question, "text": text})
    if out is not None:
        _stats["remote"] += 1
        return out
    _stats["local"] += 1
    from . import arena
    return arena.interview_feedback(question, text, kind)
