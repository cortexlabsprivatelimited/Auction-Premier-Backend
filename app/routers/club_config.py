import asyncpg
from fastapi import APIRouter, Depends, File, UploadFile
from supabase import Client

from app.dependencies import get_current_user, get_db, get_supabase_admin, require_owner
from app.schemas.club_config import ClubConfigOut, ClubConfigUpdate, LogoUploadResponse
from app.security import AuthenticatedUser
from app.services import club_config_service, storage_service

router = APIRouter(prefix="/club-config", tags=["club-config"])


@router.get("", response_model=ClubConfigOut)
async def get_club_config(
    user: AuthenticatedUser = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db),
) -> ClubConfigOut:
    return await club_config_service.get_club_config(conn, user.id)


@router.put("", response_model=ClubConfigOut)
async def put_club_config(
    body: ClubConfigUpdate,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> ClubConfigOut:
    return await club_config_service.save_club_config(conn, user.id, body)


@router.post("/logo", response_model=LogoUploadResponse)
async def upload_logo(
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(require_owner),
    supabase_admin: Client = Depends(get_supabase_admin),
) -> LogoUploadResponse:
    url = await storage_service.upload_image(supabase_admin, "logos", user.id, file)
    return LogoUploadResponse(logo_url=url)
