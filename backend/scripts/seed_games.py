"""Idempotent seed script for initial game & server dictionary (game_options)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import AsyncSessionLocal, engine  # noqa: E402
from app.models.game_option import GameOption  # noqa: E402

INITIAL_GAMES: list[tuple[str, str, int]] = [
    ("王者荣耀", "微信区", 10),
    ("王者荣耀", "QQ区", 20),
    ("英雄联盟", "艾欧尼亚", 30),
    ("英雄联盟", "峡谷之巅", 40),
    ("英雄联盟", "其他大区", 50),
    ("无畏契约", "国服", 60),
    ("无畏契约", "亚服", 70),
    ("三角洲行动", "国服", 80),
    ("原神 / 崩铁", "官服", 90),
    ("原神 / 崩铁", "B服", 100),
]


async def seed_games() -> tuple[int, int]:
    inserted = 0
    skipped = 0
    async with AsyncSessionLocal() as session:
        for game_name, server_name, sort_order in INITIAL_GAMES:
            exists = await session.scalar(
                select(GameOption.id).where(
                    GameOption.game_name == game_name,
                    GameOption.server_name == server_name,
                )
            )
            if exists is not None:
                skipped += 1
                continue
            session.add(
                GameOption(
                    game_name=game_name,
                    server_name=server_name,
                    is_active=True,
                    sort_order=sort_order,
                )
            )
            inserted += 1
        await session.commit()
    await engine.dispose()
    await asyncio.sleep(0.05)
    return inserted, skipped


def main() -> None:
    inserted, skipped = asyncio.run(seed_games())
    print(f"game_options seed finished: inserted={inserted}, skipped={skipped}")


if __name__ == "__main__":
    main()
