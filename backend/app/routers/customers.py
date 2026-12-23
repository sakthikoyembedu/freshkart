"""Customer profile, saved address CRUD, and DPDP account deletion request."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import UserRole, UserStatus
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.store import GpsZone
from app.models.users import Address, User
from app.schemas.common import MessageResponse, UserPublic
from app.schemas.customers import (
    AddressCreate,
    AddressResponse,
    AddressUpdate,
    CustomerProfileUpdate,
    DeleteAccountRequest,
)
from app.services.audit_service import log_audit
from app.utils.ids import next_address_id
from app.utils.validators import normalize_indian_phone, validate_pin

router = APIRouter(prefix="/customers", tags=["Customers"])


def _serialize_address(db: Session, addr: Address) -> AddressResponse:
    zone = db.get(GpsZone, addr.pin)
    return AddressResponse(
        id=addr.id,
        user_id=addr.user_id,
        label=addr.label,
        receiver_name=addr.receiver_name,
        phone=addr.phone,
        line1=addr.line1,
        landmark=addr.landmark,
        city=addr.city,
        pin=addr.pin,
        lat=addr.lat,
        lng=addr.lng,
        location_scope=addr.location_scope,
        is_default=bool(addr.is_default),
        is_serviceable=bool(zone and zone.is_active),
    )


@router.get("/me", response_model=UserPublic)
def get_my_profile(current_user: User = Depends(require_roles(UserRole.CUSTOMER))) -> UserPublic:
    return UserPublic.from_orm_user(current_user)


@router.put("/me", response_model=UserPublic)
def update_my_profile(
    payload: CustomerProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> UserPublic:
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.email is not None:
        email = payload.email.strip().lower() or None
        if email:
            dup = db.scalars(select(User).where(User.email == email, User.id != current_user.id)).first()
            if dup:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already in use.")
        current_user.email = email
    db.commit()
    db.refresh(current_user)
    return UserPublic.from_orm_user(current_user)


@router.get("/me/addresses", response_model=list[AddressResponse])
def list_my_addresses(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> list[AddressResponse]:
    rows = db.scalars(
        select(Address).where(Address.user_id == current_user.id).order_by(Address.is_default.desc(), Address.created_at)
    ).all()
    return [_serialize_address(db, r) for r in rows]


@router.post("/me/addresses", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
def create_address(
    payload: AddressCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> AddressResponse:
    try:
        pin = validate_pin(payload.pin)
        phone = normalize_indian_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if payload.is_default:
        for existing in db.scalars(select(Address).where(Address.user_id == current_user.id)).all():
            existing.is_default = 0

    addr = Address(
        id=next_address_id(current_user.id),
        user_id=current_user.id,
        label=payload.label.strip(),
        receiver_name=payload.receiver_name.strip(),
        phone=phone,
        line1=payload.line1.strip(),
        landmark=payload.landmark,
        city=payload.city.strip(),
        pin=pin,
        lat=payload.lat,
        lng=payload.lng,
        location_scope=payload.location_scope,
        is_default=1 if payload.is_default else 0,
    )
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return _serialize_address(db, addr)


@router.put("/me/addresses/{address_id}", response_model=AddressResponse)
def update_address(
    address_id: str,
    payload: AddressUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> AddressResponse:
    addr = db.get(Address, address_id)
    if addr is None or addr.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found.")

    if payload.label is not None:
        addr.label = payload.label.strip()
    if payload.receiver_name is not None:
        addr.receiver_name = payload.receiver_name.strip()
    if payload.phone is not None:
        try:
            addr.phone = normalize_indian_phone(payload.phone)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if payload.line1 is not None:
        addr.line1 = payload.line1.strip()
    if payload.landmark is not None:
        addr.landmark = payload.landmark
    if payload.city is not None:
        addr.city = payload.city.strip()
    if payload.pin is not None:
        try:
            addr.pin = validate_pin(payload.pin)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if payload.lat is not None:
        addr.lat = payload.lat
    if payload.lng is not None:
        addr.lng = payload.lng
    if payload.location_scope is not None:
        addr.location_scope = payload.location_scope
    if payload.is_default is not None:
        if payload.is_default:
            for existing in db.scalars(select(Address).where(Address.user_id == current_user.id)).all():
                existing.is_default = 0
        addr.is_default = 1 if payload.is_default else 0

    db.commit()
    db.refresh(addr)
    return _serialize_address(db, addr)


@router.delete("/me/addresses/{address_id}", response_model=MessageResponse)
def delete_address(
    address_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> MessageResponse:
    addr = db.get(Address, address_id)
    if addr is None or addr.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found.")
    db.delete(addr)
    db.commit()
    return MessageResponse(message=f"Address {address_id} removed.")


@router.post("/me/delete-request", response_model=MessageResponse)
def request_dpdp_deletion(
    payload: DeleteAccountRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> MessageResponse:
    old_status = current_user.status
    current_user.status = UserStatus.DELETION_REQUESTED.value
    log_audit(
        db,
        actor_name=current_user.full_name,
        actor_role=current_user.role,
        action="DPDP_DELETE_REQUEST",
        entity=f"user:{current_user.id}",
        old_value=old_status,
        new_value="Deletion Requested",
        channel="Customer App",
    )
    db.commit()
    return MessageResponse(
        message=(
            "Your DPDP account deletion request has been recorded. "
            "Completed order & tax ledger records remain retained per statutory requirements."
        )
    )
