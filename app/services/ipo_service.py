"""
IPO Refresh and Management Service.
Handles independent registrar updates, partial failure recovery,
safe upserts, and stale record retention.
"""
import re
import threading
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from app.models.registrar import Registrar
from app.models.ipo import Ipo
from app.automation.browser_manager import BrowserManager
from app.automation.kfin_adapter import KFinRegistrarAdapter
from app.automation.mufg_adapter import MufgIntimeRegistrarAdapter
from app.automation.bigshare_adapter import BigshareRegistrarAdapter
from app.automation.base_adapter import DiscoveredIpo
from app.schemas.ipo_schema import RefreshSummaryResponse, RegistrarSummary

def normalize_ipo_name(name: str) -> str:
    """Normalize IPO name for clean searching, sorting, and comparison."""
    cleaned = re.sub(r"\s+", " ", name).strip()
    return cleaned.upper()

class IpoRefreshLock:
    _lock = threading.Lock()
    _is_refreshing = False

    @classmethod
    def acquire(cls) -> bool:
        with cls._lock:
            if cls._is_refreshing:
                return False
            cls._is_refreshing = True
            return True

    @classmethod
    def release(cls):
        with cls._lock:
            cls._is_refreshing = False

    @classmethod
    def is_active(cls) -> bool:
        with cls._lock:
            return cls._is_refreshing

class IpoService:
    @staticmethod
    def initialize_registrars(db: Session):
        """Ensure initial Registrar records exist in database."""
        kfin = db.query(Registrar).filter(Registrar.slug == "kfin").first()
        if not kfin:
            kfin = Registrar(
                name="KFin Technologies",
                slug="kfin",
                base_url="https://ipostatus.kfintech.com/",
                is_enabled=True
            )
            db.add(kfin)

        mufg = db.query(Registrar).filter(Registrar.slug == "mufg").first()
        if not mufg:
            mufg = Registrar(
                name="MUFG Intime",
                slug="mufg",
                base_url="https://in.mpms.mufg.com/Initial_Offer/public-issues.html",
                is_enabled=True
            )
            db.add(mufg)

        bigshare = db.query(Registrar).filter(Registrar.slug == "bigshare").first()
        if not bigshare:
            bigshare = Registrar(
                name="Bigshare Services",
                slug="bigshare",
                base_url="https://ipo.bigshareonline.com/",
                is_enabled=True
            )
            db.add(bigshare)

        db.commit()

    @staticmethod
    def get_ipos(db: Session, search: Optional[str] = None,
                 registrar_id: Optional[int] = None,
                 active_only: bool = False) -> List[Ipo]:
        query = db.query(Ipo).join(Registrar)
        if active_only:
            query = query.filter(Ipo.is_active == True)
        if registrar_id:
            query = query.filter(Ipo.registrar_id == registrar_id)
        if search:
            term = f"%{search.strip().upper()}%"
            query = query.filter(Ipo.normalized_name.ilike(term))
            
        return query.order_by(Ipo.is_active.desc(), Ipo.last_seen_at.desc(), Ipo.name.asc()).all()

    @staticmethod
    def refresh_ipo_list(db: Session, headless: bool = True) -> RefreshSummaryResponse:
        """
        Execute full refresh from all three registrars: KFin, MUFG, and Bigshare independently.
        Safe against partial failure: failure of one registrar does not wipe the others.
        """
        if not IpoRefreshLock.acquire():
            raise RuntimeError("An IPO refresh job is already in progress. Please wait.")

        now = datetime.now(timezone.utc)
        summaries: List[RegistrarSummary] = []
        overall_successes = 0

        IpoService.initialize_registrars(db)
        kfin_reg = db.query(Registrar).filter(Registrar.slug == "kfin").first()
        mufg_reg = db.query(Registrar).filter(Registrar.slug == "mufg").first()
        bigshare_reg = db.query(Registrar).filter(Registrar.slug == "bigshare").first()

        browser_manager = BrowserManager(headless=headless)
        try:
            browser_manager.start()
            
            # --- 1. KFin Technologies Refresh ---
            kfin_summary = IpoService._refresh_single_registrar(
                db=db,
                registrar=kfin_reg,
                adapter=KFinRegistrarAdapter(),
                browser_manager=browser_manager,
                now=now
            )
            summaries.append(kfin_summary)
            if kfin_summary.last_refresh_status == "SUCCESS":
                overall_successes += 1

            # --- 2. MUFG Intime Refresh ---
            mufg_summary = IpoService._refresh_single_registrar(
                db=db,
                registrar=mufg_reg,
                adapter=MufgIntimeRegistrarAdapter(),
                browser_manager=browser_manager,
                now=now
            )
            summaries.append(mufg_summary)
            if mufg_summary.last_refresh_status == "SUCCESS":
                overall_successes += 1

            # --- 3. Bigshare Services Refresh ---
            bigshare_summary = IpoService._refresh_single_registrar(
                db=db,
                registrar=bigshare_reg,
                adapter=BigshareRegistrarAdapter(),
                browser_manager=browser_manager,
                now=now
            )
            summaries.append(bigshare_summary)
            if bigshare_summary.last_refresh_status == "SUCCESS":
                overall_successes += 1

        finally:
            browser_manager.close()
            IpoRefreshLock.release()

        # Determine overall status
        if overall_successes == 3:
            status = "SUCCESS"
            message = "Successfully refreshed IPO listings from KFin Technologies, MUFG Intime, and Bigshare Services."
        elif overall_successes > 0:
            status = "PARTIAL"
            message = f"Refreshed IPO listings from {overall_successes} of 3 registrars. Other cached listings preserved."
        else:
            status = "FAILED"
            message = "Failed to refresh listings from all registrars. All existing cached records remain intact."

        return RefreshSummaryResponse(
            status=status,
            message=message,
            refreshed_at=now,
            registrars=summaries
        )

    @staticmethod
    def _refresh_single_registrar(db: Session, registrar: Registrar, adapter: Any,
                                  browser_manager: BrowserManager, now: datetime) -> RegistrarSummary:
        discovered_count = 0
        new_count = 0
        stale_count = 0
        error_msg = None

        context = browser_manager.new_context()
        page = context.new_page()
        try:
            discovered_items: List[DiscoveredIpo] = adapter.fetch_ipo_list(page)
            discovered_count = len(discovered_items)

            if discovered_count == 0:
                raise RuntimeError("No IPO options discovered on the official page (empty or changed DOM structure).")

            discovered_source_ids = set()

            for item in discovered_items:
                source_id = str(item.source_option_id).strip()
                name = item.name.strip()
                norm_name = normalize_ipo_name(name)
                discovered_source_ids.add(source_id)

                existing_ipo = db.query(Ipo).filter(
                    Ipo.registrar_id == registrar.id,
                    Ipo.source_option_id == source_id
                ).first()

                if existing_ipo:
                    existing_ipo.name = name
                    existing_ipo.normalized_name = norm_name
                    existing_ipo.is_active = True
                    existing_ipo.last_seen_at = now
                    existing_ipo.last_successful_refresh_at = now
                else:
                    new_ipo = Ipo(
                        registrar_id=registrar.id,
                        source_option_id=source_id,
                        name=name,
                        normalized_name=norm_name,
                        is_active=True,
                        first_seen_at=now,
                        last_seen_at=now,
                        last_successful_refresh_at=now
                    )
                    db.add(new_ipo)
                    new_count += 1

            # Mark previously active IPOs not in this refresh as inactive (stale) without deleting
            all_existing = db.query(Ipo).filter(
                Ipo.registrar_id == registrar.id,
                Ipo.is_active == True
            ).all()

            for ipo in all_existing:
                if ipo.source_option_id not in discovered_source_ids:
                    ipo.is_active = False
                    stale_count += 1

            registrar.last_refresh_at = now
            registrar.last_refresh_status = "SUCCESS"
            registrar.last_refresh_error = None
            db.commit()

            return RegistrarSummary(
                name=registrar.name,
                slug=registrar.slug,
                last_refresh_at=now,
                last_refresh_status="SUCCESS",
                discovered_count=discovered_count,
                new_count=new_count,
                stale_count=stale_count,
                error=None
            )

        except Exception as e:
            db.rollback()
            error_msg = str(e)[:250]
            registrar.last_refresh_at = now
            registrar.last_refresh_status = "FAILED"
            registrar.last_refresh_error = error_msg
            db.commit()

            return RegistrarSummary(
                name=registrar.name,
                slug=registrar.slug,
                last_refresh_at=registrar.last_refresh_at,
                last_refresh_status="FAILED",
                discovered_count=0,
                new_count=0,
                stale_count=0,
                error=error_msg
            )
        finally:
            page.close()
            context.close()
