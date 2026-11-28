import asyncio
import sys

from sqlalchemy import text

from .config import settings
from .db import engine, init_db


async def main() -> int:
    kind = settings.database_url.split(":", 1)[0]
    try:
        await init_db()
        async with engine.connect() as conn:
            await conn.execute(text("select 1"))
    except Exception as e:
        print("Database check failed (%s): %s" % (kind, type(e).__name__))
        return 1
    print("Database reachable: %s" % kind)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
