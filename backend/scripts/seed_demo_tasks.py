"""Idempotent seed script for initial demo users & realistic beta tasks.

Usage:
  cd backend
  uv run python scripts/seed_demo_tasks.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.enums import TaskStatus, TaskVisibility, UserRole  # noqa: E402
from app.core.security import encrypt_contact, hash_password  # noqa: E402
from app.db.session import AsyncSessionLocal, engine  # noqa: E402
from app.models import GameOption, Task, User  # noqa: E402

DEMO_TASKS: list[tuple[str, str, str, str, str]] = [
    (
        "王者荣耀",
        "微信区",
        "赛季末星耀二冲王者 10 星（纯手打）",
        "当前星耀二 3 星，常用打野/发育路，英雄池齐全。"
        "要求纯手打不掉信誉分，每晚 20:00-24:00 账号空闲可打。",
        "120元打包",
    ),
    (
        "王者荣耀",
        "QQ区",
        "巅峰赛 1600 冲 1800 分，中单/打野优先",
        "希望找国服或小国标实力打手，胜率 70% 以上，支持打一局看一眼战绩，拒绝任何科技脚本。",
        "45元/100分",
    ),
    (
        "英雄联盟",
        "艾欧尼亚",
        "翡翠三上钻石四，单双排稳上分",
        "主玩上单和打野，隐藏分正常（赢一把加 23 分）。三天内打完即可，时间灵活可沟通。",
        "180元打包",
    ),
    (
        "无畏契约",
        "国服",
        "钻石二冲超凡一，决斗位枪刚优先",
        "本赛季已有基础段位，要求绿色纯手打不骂人不开麦炸鱼，每晚 21 点后可上号。",
        "220元打包",
    ),
    (
        "三角洲行动",
        "国服",
        "周末护航带清任务 + 稳定撤离 5 局",
        "主要做赛季主线和几张高危图撤离任务，找熟悉地图点位的稳定队友带飞。",
        "30元/局",
    ),
]


async def seed_demo_tasks() -> tuple[int, int]:
    if get_settings().is_production:
        raise RuntimeError("Refusing to seed hardcoded demo accounts/tasks in production.")
    inserted = 0
    skipped = 0
    async with AsyncSessionLocal() as session:
        poster = await session.scalar(select(User).where(User.username == "demo_poster"))
        if poster is None:
            poster = User(
                username="demo_poster",
                nickname="内测发单示例号",
                password_hash=hash_password("DemoPass123!"),
                role=UserRole.USER.value,
                is_banned=False,
                token_version=1,
            )
            session.add(poster)
            await session.flush()

        booster = await session.scalar(select(User).where(User.username == "demo_booster"))
        if booster is None:
            booster = User(
                username="demo_booster",
                nickname="内测打手示例号",
                password_hash=hash_password("DemoPass123!"),
                role=UserRole.USER.value,
                is_banned=False,
                token_version=1,
            )
            session.add(booster)
            await session.flush()

        for game_name, server_name, title, description, reward_note in DEMO_TASKS:
            game = await session.scalar(
                select(GameOption).where(
                    GameOption.game_name == game_name,
                    GameOption.server_name == server_name,
                )
            )
            if game is None:
                skipped += 1
                continue

            existing_task = await session.scalar(
                select(Task.id).where(Task.poster_id == poster.id, Task.title == title)
            )
            if existing_task is not None:
                skipped += 1
                continue

            session.add(
                Task(
                    poster_id=poster.id,
                    game_option_id=game.id,
                    title=title,
                    description=description,
                    reward_note=reward_note,
                    poster_contact=encrypt_contact("示例联系方式（仅匹配后可见）"),
                    status=TaskStatus.OPEN.value,
                    visibility=TaskVisibility.VISIBLE.value,
                )
            )
            inserted += 1

        await session.commit()

    await engine.dispose()
    await asyncio.sleep(0.05)
    return inserted, skipped


def main() -> None:
    inserted, skipped = asyncio.run(seed_demo_tasks())
    print(f"demo_tasks seed finished: inserted={inserted}, skipped={skipped}")


if __name__ == "__main__":
    main()
