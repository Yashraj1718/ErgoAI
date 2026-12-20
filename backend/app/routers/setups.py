from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.db import get_cursor, is_duplicate_key
from app.errors import ApiError, not_found
from app.repositories import calibrations as calibrations_repo
from app.repositories import monitoring as monitoring_repo
from app.repositories import setups as setups_repo
from app.schemas.setups import CalibrationCreate, CalibrationOut, SetupCreate, SetupOut, SetupUpdate
from app.security.deps import current_user
from app.security.sessions import CurrentUser

router = APIRouter(prefix="/setups", tags=["setups"])

Id = Annotated[int, Path(ge=1, le=2**63 - 1)]


def _duplicate_name() -> ApiError:
    return ApiError(409, "setup_name_taken", "You already have a setup with this name.",
                    {"name": "Choose a different name."})


@router.get("", response_model=list[SetupOut])
def list_setups(include_archived: bool = Query(False), user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        return setups_repo.list_setups(cur, user.id, include_archived)


@router.post("", response_model=SetupOut, status_code=status.HTTP_201_CREATED)
def create_setup(body: SetupCreate, user: CurrentUser = Depends(current_user)):
    try:
        with get_cursor(commit=True) as cur:
            setup_id = setups_repo.create_setup(cur, user.id, body.name, body.description or None)
            return setups_repo.get_setup(cur, user.id, setup_id)
    except Exception as e:
        if is_duplicate_key(e):
            raise _duplicate_name() from e
        raise


@router.get("/{setup_id}", response_model=SetupOut)
def get_setup(setup_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        return setups_repo.get_setup(cur, user.id, setup_id)


@router.patch("/{setup_id}", response_model=SetupOut)
def update_setup(body: SetupUpdate, setup_id: Id, user: CurrentUser = Depends(current_user)):
    fields = body.model_dump(exclude_unset=True)
    if "description" in fields and not fields["description"]:
        fields["description"] = None  # empty string clears the description
    if "name" in fields and fields["name"] is None:
        raise ApiError(422, "validation_failed", "Some fields need attention.", {"name": "A name is required."})
    try:
        with get_cursor(commit=True) as cur:
            setups_repo.get_setup(cur, user.id, setup_id)  # 404 first
            setups_repo.update_setup(cur, user.id, setup_id, fields)
            return setups_repo.get_setup(cur, user.id, setup_id)
    except Exception as e:
        if is_duplicate_key(e):
            raise _duplicate_name() from e
        raise


@router.post("/{setup_id}/archive", response_model=SetupOut)
def archive_setup(setup_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        setups_repo.set_archived(cur, user.id, setup_id, True)
        monitoring_repo.end_open_sessions(cur, user.id, setup_id=setup_id)
        return setups_repo.get_setup(cur, user.id, setup_id)


@router.post("/{setup_id}/unarchive", response_model=SetupOut)
def unarchive_setup(setup_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        setups_repo.set_archived(cur, user.id, setup_id, False)
        return setups_repo.get_setup(cur, user.id, setup_id)


# --- Calibration versions --------------------------------------------------

@router.get("/{setup_id}/calibrations", response_model=list[CalibrationOut])
def list_calibrations(setup_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        return calibrations_repo.list_calibrations(cur, user.id, setup_id)


@router.get("/{setup_id}/calibrations/current", response_model=CalibrationOut)
def current_calibration(setup_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor() as cur:
        setups_repo.get_setup(cur, user.id, setup_id)
        current = calibrations_repo.get_current(cur, user.id, setup_id)
    if current is None:
        raise not_found("calibration")
    return current


@router.post("/{setup_id}/calibrations", response_model=CalibrationOut, status_code=status.HTTP_201_CREATED)
def create_calibration(body: CalibrationCreate, setup_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        return calibrations_repo.create_version(
            cur, user.id, setup_id, body.shoulder_tilt, body.head_tilt, body.neck_inclination, body.sample_count)


@router.post("/{setup_id}/calibrations/{calibration_id}/restore", response_model=CalibrationOut,
             status_code=status.HTTP_201_CREATED)
def restore_calibration(setup_id: Id, calibration_id: Id, user: CurrentUser = Depends(current_user)):
    with get_cursor(commit=True) as cur:
        return calibrations_repo.restore_version(cur, user.id, setup_id, calibration_id)
