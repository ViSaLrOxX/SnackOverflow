import os
import re


def clean_value(value):
    if value[:1] in ("\"", "'"):
        end = value.find(value[0], 1)
        if end > 0:
            return value[1:end]
        return value
    m = re.search(r"\s#", value)
    return value[:m.start()].rstrip() if m else value


def parse(text):
    text = text.lstrip("\ufeff")
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        if name.startswith("export "):
            name = name[7:].strip()
        value = value.strip()
        value = clean_value(value)
        if name:
            out[name] = value
    return out


def load(paths):
    used = []
    for p in paths:
        if not os.path.isfile(p):
            continue
        with open(p, encoding="utf-8-sig") as f:
            for k, v in parse(f.read()).items():
                if v and not os.environ.get(k):
                    os.environ[k] = v
        used.append(p)
    return used


def default_paths():
    if os.environ.get("WHISPER_NO_DOTENV"):
        return []
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = [os.path.join(root, ".env")]
    here = os.path.join(os.getcwd(), ".env")
    if here not in paths:
        paths.append(here)
    return paths
