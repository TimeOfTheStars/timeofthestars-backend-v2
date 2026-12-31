import hashlib
import json

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session, require_staff
from app.models.game import Game
from app.schemas.game import (
    GameCreate,
    GameEventRead,
    GameRead,
    GameTeamStatRead,
    GameUpdate,
    GameWithProtocol,
    PlayerStatLineRead,
    ProtocolRequest,
)
from app.services import competition_service, game_service
from app.services.competition_service import ValidationError

router = APIRouter(prefix="/games", tags=["Games"])


async def _get_or_404(db: AsyncSession, game_id: int):
    game = await game_service.get(db, game_id)
    if game is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Матч не найден")
    return game


@router.get("", response_model=list[GameRead])
async def list_games(
    competition_id: int | None = None,
    team_id: int | None = None,
    db: AsyncSession = Depends(get_session),
):
    return await game_service.list_games(db, competition_id=competition_id, team_id=team_id)


def _protocol_version(result: GameWithProtocol) -> str:
    # Participation order is unspecified. The order of events is significant.
    data = result.model_dump(mode="json")
    data["player_stats"].sort(key=lambda row: row["player_id"])
    data["team_stats"].sort(key=lambda row: row["team_id"])
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


@router.get("/{game_id}", response_model=GameWithProtocol)
async def get_game(game_id: int, response: Response, db: AsyncSession = Depends(get_session)):
    result = await _read_protocol(db, game_id)
    response.headers["X-Protocol-Version"] = _protocol_version(result)
    return result


async def _read_protocol(db: AsyncSession, game_id: int) -> GameWithProtocol:
    game = await game_service.get_with_protocol(db, game_id)
    if game is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Матч не найден")
    result = GameWithProtocol.model_validate(game, from_attributes=True)
    # Собираем через model_validate, а не поле за полем: иначе каждое новое поле
    # схемы приходится дописывать ещё и здесь.
    result.player_stats = [
        PlayerStatLineRead.model_validate(ps, from_attributes=True) for ps in game.player_stats
    ]
    # Порядок таймлайна задан order_by у связи Game.events
    result.events = [
        GameEventRead.model_validate(ev, from_attributes=True) for ev in game.events
    ]
    # Штраф по командам не хранится, а считается из событий — досыпаем его в
    # командные итоги, чтобы фронт получил все цифры «итогов матча» разом.
    penalties = game_service.team_penalty_minutes(game.events)
    result.team_stats = [
        GameTeamStatRead.model_validate(ts, from_attributes=True).model_copy(
            update={"penalty_minutes": penalties.get(ts.team_id, 0)}
        )
        for ts in game.team_stats
    ]
    return result


@router.post("", response_model=GameRead, status_code=status.HTTP_201_CREATED)
async def create_game(
    payload: GameCreate, db: AsyncSession = Depends(get_session), _=Depends(require_staff)
):
    if await competition_service.get(db, payload.competition_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Соревнование не найдено")
    return await game_service.create(db, payload)


@router.put("/{game_id}", response_model=GameRead)
async def update_game(
    game_id: int,
    payload: GameUpdate,
    db: AsyncSession = Depends(get_session),
    _=Depends(require_staff),
):
    game = await _get_or_404(db, game_id)
    return await game_service.update(db, game, payload)


@router.delete("/{game_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_game(
    game_id: int, db: AsyncSession = Depends(get_session), _=Depends(require_staff)
):
    game = await _get_or_404(db, game_id)
    await game_service.delete(db, game)


@router.put("/{game_id}/protocol", response_model=GameWithProtocol)
async def save_protocol(
    game_id: int,
    payload: ProtocolRequest,
    response: Response,
    db: AsyncSession = Depends(get_session),
    _=Depends(require_staff),
    version: str | None = Header(default=None, alias="X-Protocol-Version"),
):
    # Serialize writes on the parent row, even when only event rows change.
    # Older clients can still submit without a version.
    await db.scalar(select(Game.id).where(Game.id == game_id).with_for_update())
    game = await _get_or_404(db, game_id)
    if version is not None:
        current = await _read_protocol(db, game_id)
        if _protocol_version(current) != version:
            raise HTTPException(status_code=412, detail="Протокол изменён. Обновите матч.")
    try:
        await game_service.save_protocol(db, game, payload)
    except ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    # The version check loaded relationships before the replacement.
    db.expire(game, ["events", "player_stats", "team_stats"])
    return await get_game(game_id, response, db)
