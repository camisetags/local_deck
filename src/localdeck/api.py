import errno
import json
from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict

from localdeck.chrome import ProfileDiscoveryError
from localdeck.destination import InvalidDestination, UnknownDestination
from localdeck.history import History
from localdeck.jobs import JOB_ERRORS
from localdeck.library import (
    LibraryUnavailable,
    NetworkUnavailable,
    ProviderAuthChanged,
    SessionExpired,
)
from localdeck.media import MediaDownloadError
from localdeck.security import authorize
from localdeck.selection import incremental_candidates, manual_candidates
from localdeck.services import LibraryNotLoaded, ProfileNotFound

router = APIRouter(prefix="/api", dependencies=[Depends(authorize)])


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmptyRequest(StrictRequest):
    pass


class ProfileRequest(StrictRequest):
    profile_key: str


class DestinationRequest(StrictRequest):
    destination_id: str


class ManualRequest(DestinationRequest):
    ids: list[str]


class IncrementalRequest(DestinationRequest):
    confirmed: Literal[True]


def get_services(request: Request):
    return request.app.state.services


def _profiles(services):
    return [{"key": item.key, "name": item.name} for item in services.profiles()]


def _status(services):
    status = asdict(services.prerequisites())
    status["library_loaded"] = services.state.profile is not None
    return status


@router.get("/status")
def status(services=Depends(get_services)):
    return _status(services)


@router.get("/profiles")
def profiles(services=Depends(get_services)):
    return _profiles(services)


@router.post("/library/load")
def load_library(body: ProfileRequest, services=Depends(get_services)):
    profile = services.profile(body.profile_key)
    songs = services.load(profile)
    return {"songs": [asdict(song) for song in songs]}


@router.post("/destinations/choose")
def choose_destination(_body: EmptyRequest | None = None, services=Depends(get_services)):
    destination = services.destinations.choose()
    return asdict(destination) if destination is not None else None


def _manual_songs(body, services, root):
    completed = History(root).completed()
    return manual_candidates(set(body.ids), services.songs, completed)


@router.post("/jobs/manual")
async def start_manual(body: ManualRequest, services=Depends(get_services)):
    root = services.destinations.resolve(body.destination_id)
    songs = _manual_songs(body, services, root)
    if not songs:
        return {"job_id": None}
    job_id = await services.jobs.start(songs, services.context(root))
    return {"job_id": job_id}


def _incremental_songs(body, services):
    root = services.destinations.resolve(body.destination_id)
    songs = incremental_candidates(services.songs, History(root).completed())
    return root, songs


@router.post("/jobs/incremental/preview")
def preview_incremental(body: DestinationRequest, services=Depends(get_services)):
    _root, songs = _incremental_songs(body, services)
    ids = [song.id for song in songs]
    return {"count": len(ids), "ids": ids}


@router.post("/jobs/incremental")
async def start_incremental(body: IncrementalRequest, services=Depends(get_services)):
    root, songs = _incremental_songs(body, services)
    if not songs:
        return {"job_id": None}
    job_id = await services.jobs.start(songs, services.context(root))
    return {"job_id": job_id}


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str, services=Depends(get_services)):
    services.jobs.cancel(job_id)
    return {"status": "cancel_requested"}


@router.post("/jobs/{job_id}/retry")
async def retry_job(job_id: str, services=Depends(get_services)):
    return {"job_id": await services.jobs.retry_failed(job_id)}


def _safe_job_error(error) -> dict[str, str]:
    code = error.get("code") if isinstance(error, dict) else None
    return JOB_ERRORS.get(code, JOB_ERRORS["track_unavailable"]).copy()


def _redact_items(items) -> None:
    for item in items:
        if item.get("error"):
            item["error"] = _safe_job_error(item["error"])


def _redacted_event(event: str) -> str:
    if not event.startswith("data: "):
        return event
    payload = json.loads(event.removeprefix("data: ").strip())
    _redact_items(payload.get("items", []))
    return f"data: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\n\n"


async def _safe_events(events):
    async for event in events:
        yield _redacted_event(event)


@router.get("/jobs/{job_id}/events")
def job_events(job_id: str, services=Depends(get_services)):
    services.jobs.snapshot(job_id)
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(
        _safe_events(services.jobs.events(job_id)), media_type="text/event-stream", headers=headers
    )


ERRORS = {
    ProfileDiscoveryError: (
        409,
        "profile_state_unavailable",
        "Não foi possível ler os perfis. Abra o Chrome e tente novamente.",
    ),
    SessionExpired: (
        401,
        "session_expired",
        "Sua sessão expirou. Escolha outro perfil ou entre novamente no YouTube Music.",
    ),
    ProviderAuthChanged: (
        502,
        "provider_auth_changed",
        "O acesso mudou. Escolha outro perfil ou entre novamente no YouTube Music.",
    ),
    NetworkUnavailable: (503, "network_unavailable", "A rede está indisponível. Tente novamente."),
    LibraryUnavailable: (502, "library_unavailable", "Não foi possível carregar suas curtidas."),
    ProfileNotFound: (404, "profile_not_found", "Escolha um perfil do Chrome disponível."),
    LibraryNotLoaded: (409, "library_not_loaded", "Carregue suas curtidas antes de baixar."),
    UnknownDestination: (
        404,
        "destination_not_authorized",
        "Escolha novamente a pasta de destino.",
    ),
    InvalidDestination: (400, "invalid_destination", "Escolha uma pasta existente e gravável."),
    MediaDownloadError: (409, "track_unavailable", "A faixa não está disponível para baixar."),
    KeyError: (404, "job_not_found", "O processamento solicitado não está mais disponível."),
    ValueError: (409, "invalid_job_state", "Esta ação não está disponível para o processamento."),
}


def _error_details(error: Exception):
    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return 507, "disk_full", "O destino está sem espaço. Libere espaço e tente novamente."
    for error_type, details in ERRORS.items():
        if isinstance(error, error_type):
            return details
    return 500, "internal_error", "Ocorreu um erro interno. Tente novamente."


def domain_error(_request: Request, error: Exception) -> JSONResponse:
    status_code, code, message = _error_details(error)
    return JSONResponse({"error": {"code": code, "message": message}}, status_code)


def configure_error_handlers(app) -> None:
    handled = tuple(ERRORS) + (OSError, Exception)
    for error_type in handled:
        app.add_exception_handler(error_type, domain_error)
