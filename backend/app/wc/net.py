from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request


class CloudError(Exception):
    pass


def http(url, data=None, headers=None, method=None, timeout=60):
    merged = {"User-Agent": "WhisperChain/5"}
    merged.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=merged, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        raise CloudError("HTTP %d from %s" % (e.code, urllib.parse.urlparse(url).netloc))
    except Exception as e:
        raise CloudError("request failed: %s" % type(e).__name__)
