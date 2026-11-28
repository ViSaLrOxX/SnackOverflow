from __future__ import annotations

import sys

from . import uploadscan


def main() -> int:
    try:
        dest, digest = uploadscan.fetch_nsfw_model()
    except Exception as e:
        print("Could not download the NSFW model: %s" % e)
        return 1
    print("Saved %s (sha256 %s)" % (dest, digest))
    ok, why = uploadscan.nsfw_available()
    print("Ready." if ok else why)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
