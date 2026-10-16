"""
Service for managing PAN profiles.
Handles validation, duplicate detection via keyed HMAC, authenticated encryption,
and secure retrieval.
"""
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.models.pan_profile import PanProfile
from app.services.encryption_service import encryption_service, PAN_REGEX

class PanService:
    @staticmethod
    def create_pan_profile(db: Session, pan: str, display_name: Optional[str] = None) -> PanProfile:
        """
        Encrypts and stores a new PAN profile.
        Fails if a profile with the same PAN (same HMAC fingerprint) already exists.
        """
        encrypted_pan, fingerprint, masked_pan = encryption_service.encrypt_pan(pan)
        
        # Check duplicate using keyed HMAC fingerprint
        existing = db.query(PanProfile).filter(PanProfile.pan_fingerprint == fingerprint).first()
        if existing:
            raise ValueError(f"A profile with PAN ending in ...{masked_pan[-4:]} already exists ('{existing.display_name or 'Unnamed'}').")
            
        profile = PanProfile(
            display_name=display_name.strip() if display_name else None,
            encrypted_pan=encrypted_pan,
            encryption_version="v1",
            pan_fingerprint=fingerprint,
            masked_pan=masked_pan,
            is_active=True
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def get_profiles(db: Session, search: Optional[str] = None, active_only: bool = False) -> List[PanProfile]:
        query = db.query(PanProfile)
        if active_only:
            query = query.filter(PanProfile.is_active == True)
        if search:
            s = f"%{search.strip().upper()}%"
            query = query.filter(
                or_(
                    PanProfile.display_name.ilike(f"%{search.strip()}%"),
                    PanProfile.masked_pan.ilike(s)
                )
            )
        return query.order_by(PanProfile.created_at.desc()).all()

    @staticmethod
    def get_profile_by_id(db: Session, profile_id: int) -> Optional[PanProfile]:
        return db.query(PanProfile).filter(PanProfile.id == profile_id).first()

    @staticmethod
    def update_profile(db: Session, profile_id: int, display_name: Optional[str] = None,
                       pan: Optional[str] = None,
                       is_active: Optional[bool] = None) -> PanProfile:
        profile = PanService.get_profile_by_id(db, profile_id)
        if not profile:
            raise ValueError("PAN Profile not found.")
            
        if display_name is not None:
            profile.display_name = display_name.strip() if display_name else None

        if pan is not None and pan.strip():
            norm_pan = pan.strip().upper()
            encrypted_pan, fingerprint, masked_pan = encryption_service.encrypt_pan(norm_pan)
            # Check duplicate against OTHER profiles
            existing = db.query(PanProfile).filter(
                PanProfile.pan_fingerprint == fingerprint,
                PanProfile.id != profile_id
            ).first()
            if existing:
                raise ValueError(f"Another profile with PAN ending in ...{masked_pan[-4:]} already exists ('{existing.display_name or 'Unnamed'}').")
            profile.encrypted_pan = encrypted_pan
            profile.pan_fingerprint = fingerprint
            profile.masked_pan = masked_pan

        if is_active is not None:
            profile.is_active = is_active
            
        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def delete_profile(db: Session, profile_id: int) -> bool:
        profile = PanService.get_profile_by_id(db, profile_id)
        if not profile:
            raise ValueError("PAN Profile not found.")
        db.delete(profile)
        db.commit()
        return True

    @staticmethod
    def get_decrypted_pan(profile: PanProfile) -> str:
        """Decrypt PAN in-memory strictly for Playwright worker submission."""
        return encryption_service.decrypt_pan(profile.encrypted_pan)

    @staticmethod
    def get_active_count(db: Session) -> int:
        return db.query(PanProfile).filter(PanProfile.is_active == True).count()
