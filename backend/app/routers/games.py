from fastapi import APIRouter

from app.core.deps import DbSession
from app.schemas.task import GameOptionOut
from app.services.task_service import list_active_game_options

games_router = APIRouter(prefix="/games", tags=["games"])


@games_router.get(
    "",
    response_model=list[GameOptionOut],
    operation_id="listGameOptions",
)
async def list_games(db: DbSession) -> list[GameOptionOut]:
    return await list_active_game_options(db)
