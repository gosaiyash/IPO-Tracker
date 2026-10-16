"""
Unit tests for IPO refresh workflow, normalization, deduplication, and partial failure data preservation.
"""
import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base
from app.models.registrar import Registrar
from app.models.ipo import Ipo
from app.services.ipo_service import IpoService, normalize_ipo_name
from app.automation.base_adapter import DiscoveredIpo

@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    IpoService.initialize_registrars(session)
    yield session
    session.close()

def test_normalization():
    assert normalize_ipo_name("  Test  Company   Limited  ") == "TEST COMPANY LIMITED"
    assert normalize_ipo_name("Vishal Nirmiti Limited - IPO") == "VISHAL NIRMITI LIMITED - IPO"

def test_refresh_single_registrar_success(db_session):
    kfin = db_session.query(Registrar).filter(Registrar.slug == "kfin").first()
    now = datetime.now(timezone.utc)
    
    mock_adapter = MagicMock()
    mock_adapter.fetch_ipo_list.return_value = [
        DiscoveredIpo(source_option_id="101", name="Alpha Solar Ltd"),
        DiscoveredIpo(source_option_id="102", name="Beta Tech Ltd")
    ]
    
    mock_bm = MagicMock()
    mock_context = MagicMock()
    mock_page = MagicMock()
    mock_bm.new_context.return_value = mock_context
    mock_context.new_page.return_value = mock_page

    summary = IpoService._refresh_single_registrar(
        db=db_session,
        registrar=kfin,
        adapter=mock_adapter,
        browser_manager=mock_bm,
        now=now
    )

    assert summary.last_refresh_status == "SUCCESS"
    assert summary.discovered_count == 2
    assert summary.new_count == 2

    # Verify records in database
    ipos = db_session.query(Ipo).filter(Ipo.registrar_id == kfin.id).all()
    assert len(ipos) == 2
    assert ipos[0].name == "Alpha Solar Ltd"
    assert ipos[0].is_active is True

def test_partial_failure_preserves_other_registrar(db_session):
    kfin = db_session.query(Registrar).filter(Registrar.slug == "kfin").first()
    mufg = db_session.query(Registrar).filter(Registrar.slug == "mufg").first()
    now = datetime.now(timezone.utc)

    # Pre-populate MUFG with 1 existing IPO
    existing_mufg_ipo = Ipo(
        registrar_id=mufg.id,
        source_option_id="999",
        name="Existing MUFG IPO",
        normalized_name="EXISTING MUFG IPO",
        is_active=True,
        first_seen_at=now,
        last_seen_at=now,
        last_successful_refresh_at=now
    )
    db_session.add(existing_mufg_ipo)
    db_session.commit()

    # Simulate MUFG failing (exception)
    mock_failing_adapter = MagicMock()
    mock_failing_adapter.fetch_ipo_list.side_effect = RuntimeError("Connection timeout to MUFG")
    
    mock_bm = MagicMock()
    mock_context = MagicMock()
    mock_page = MagicMock()
    mock_bm.new_context.return_value = mock_context
    mock_context.new_page.return_value = mock_page

    summary = IpoService._refresh_single_registrar(
        db=db_session,
        registrar=mufg,
        adapter=mock_failing_adapter,
        browser_manager=mock_bm,
        now=now
    )

    assert summary.last_refresh_status == "FAILED"
    assert "Connection timeout" in summary.error

    # CRITICAL: Verify that existing MUFG records were NOT deleted
    retained_ipo = db_session.query(Ipo).filter(Ipo.source_option_id == "999").first()
    assert retained_ipo is not None
    assert retained_ipo.name == "Existing MUFG IPO"
    assert retained_ipo.is_active is True

def test_stale_records_marked_inactive(db_session):
    kfin = db_session.query(Registrar).filter(Registrar.slug == "kfin").first()
    now = datetime.now(timezone.utc)

    # Add 2 IPOs initially
    ipo1 = Ipo(registrar_id=kfin.id, source_option_id="1", name="IPO One", normalized_name="IPO ONE", is_active=True, first_seen_at=now, last_seen_at=now)
    ipo2 = Ipo(registrar_id=kfin.id, source_option_id="2", name="IPO Two", normalized_name="IPO TWO", is_active=True, first_seen_at=now, last_seen_at=now)
    db_session.add_all([ipo1, ipo2])
    db_session.commit()

    # Next refresh only discovers IPO One (IPO Two is gone)
    mock_adapter = MagicMock()
    mock_adapter.fetch_ipo_list.return_value = [
        DiscoveredIpo(source_option_id="1", name="IPO One")
    ]
    mock_bm = MagicMock()

    summary = IpoService._refresh_single_registrar(
        db=db_session,
        registrar=kfin,
        adapter=mock_adapter,
        browser_manager=mock_bm,
        now=now
    )

    assert summary.discovered_count == 1
    assert summary.stale_count == 1

    # Verify IPO Two is marked inactive but still preserved in database
    db_session.refresh(ipo1)
    db_session.refresh(ipo2)
    assert ipo1.is_active is True
    assert ipo2.is_active is False
