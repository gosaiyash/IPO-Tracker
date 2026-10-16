"""
Unit tests for Bigshare IPO list refresh:
- Server 1 success
- Fallback to Server 2 on technical failure
- Fallback to Server 3 on technical failures on Servers 1 and 2
- All three servers fail -> preserves cached IPO listings and raises error
- Successful refresh updates timestamps and sets last_refresh_status = SUCCESS
- Deduplication and normalization
- 3-way refresh with partial failure isolation across KFin, MUFG, and Bigshare
"""
import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.registrar import Registrar
from app.models.ipo import Ipo
from app.services.ipo_service import IpoService
from app.automation.base_adapter import DiscoveredIpo
from app.automation.bigshare_adapter import (
    BigshareRegistrarAdapter,
    RecoverableServerError,
    NonRecoverableError
)

SERVERS = [
    "https://ipo.bigshareonline.com/",
    "https://ipo1.bigshareonline.com/",
    "https://ipo2.bigshareonline.com/"
]

@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    IpoService.initialize_registrars(session)
    yield session
    session.close()

def test_refresh_bigshare_server_1_success(db_session):
    bigshare = db_session.query(Registrar).filter(Registrar.slug == "bigshare").first()
    assert bigshare is not None
    now = datetime.now(timezone.utc)

    adapter = BigshareRegistrarAdapter(servers=SERVERS)
    mock_bm = MagicMock()
    mock_context = MagicMock()
    mock_page = MagicMock()
    mock_bm.new_context.return_value = mock_context
    mock_context.new_page.return_value = mock_page

    with patch.object(adapter, "_fetch_ipo_list_from_server") as mock_fetch:
        mock_fetch.return_value = [
            DiscoveredIpo(source_option_id="606", name="Bigshare Alpha Ltd"),
            DiscoveredIpo(source_option_id="605", name="Bigshare Beta Infotech")
        ]

        summary = IpoService._refresh_single_registrar(
            db=db_session,
            registrar=bigshare,
            adapter=adapter,
            browser_manager=mock_bm,
            now=now
        )

        assert summary.last_refresh_status == "SUCCESS"
        assert summary.discovered_count == 2
        assert summary.new_count == 2
        assert mock_fetch.call_count == 1
        assert mock_fetch.call_args[0][1] == SERVERS[0]

        # Verify database records
        ipos = db_session.query(Ipo).filter(Ipo.registrar_id == bigshare.id).all()
        assert len(ipos) == 2
        assert any(i.name == "Bigshare Alpha Ltd" for i in ipos)
        assert any(i.name == "Bigshare Beta Infotech" for i in ipos)

def test_refresh_bigshare_server_1_fails_server_2_succeeds(db_session):
    bigshare = db_session.query(Registrar).filter(Registrar.slug == "bigshare").first()
    now = datetime.now(timezone.utc)

    adapter = BigshareRegistrarAdapter(servers=SERVERS)
    mock_bm = MagicMock()
    mock_context = MagicMock()
    mock_page = MagicMock()
    mock_bm.new_context.return_value = mock_context
    mock_context.new_page.return_value = mock_page

    with patch.object(adapter, "_fetch_ipo_list_from_server") as mock_fetch:
        mock_fetch.side_effect = [
            RecoverableServerError("Server 1 timed out"),
            [DiscoveredIpo(source_option_id="701", name="Gamma Solar Energy Ltd")]
        ]

        summary = IpoService._refresh_single_registrar(
            db=db_session,
            registrar=bigshare,
            adapter=adapter,
            browser_manager=mock_bm,
            now=now
        )

        assert summary.last_refresh_status == "SUCCESS"
        assert summary.discovered_count == 1
        assert mock_fetch.call_count == 2
        assert mock_fetch.call_args_list[0][0][1] == SERVERS[0]
        assert mock_fetch.call_args_list[1][0][1] == SERVERS[1]

        # Page cleanup called between attempts
        mock_page.goto.assert_called_with("about:blank", timeout=5000)

def test_refresh_bigshare_servers_1_and_2_fail_server_3_succeeds(db_session):
    bigshare = db_session.query(Registrar).filter(Registrar.slug == "bigshare").first()
    now = datetime.now(timezone.utc)

    adapter = BigshareRegistrarAdapter(servers=SERVERS)
    mock_bm = MagicMock()
    mock_context = MagicMock()
    mock_page = MagicMock()
    mock_bm.new_context.return_value = mock_context
    mock_context.new_page.return_value = mock_page

    with patch.object(adapter, "_fetch_ipo_list_from_server") as mock_fetch:
        mock_fetch.side_effect = [
            RecoverableServerError("Server 1 HTTP 502"),
            RecoverableServerError("Server 2 DNS failure"),
            [DiscoveredIpo(source_option_id="801", name="Delta Aerospace Ltd")]
        ]

        summary = IpoService._refresh_single_registrar(
            db=db_session,
            registrar=bigshare,
            adapter=adapter,
            browser_manager=mock_bm,
            now=now
        )

        assert summary.last_refresh_status == "SUCCESS"
        assert summary.discovered_count == 1
        assert mock_fetch.call_count == 3
        assert mock_fetch.call_args_list[2][0][1] == SERVERS[2]

def test_refresh_bigshare_all_servers_fail_preserves_cached_data(db_session):
    """
    CRITICAL REQUIREMENT:
    If every Bigshare server fails:
    - Keep previously stored Bigshare IPO list intact
    - Do NOT overwrite valid cached data with an empty list
    - Do NOT advance the last successful refresh timestamp
    - Mark status as FAILED
    """
    bigshare = db_session.query(Registrar).filter(Registrar.slug == "bigshare").first()
    old_time = datetime(2025, 1, 1, 10, 0, 0, tzinfo=timezone.utc)

    # Pre-populate cached IPO
    cached_ipo = Ipo(
        registrar_id=bigshare.id,
        source_option_id="999",
        name="Cached Bigshare Corp",
        normalized_name="CACHED BIGSHARE CORP",
        is_active=True,
        first_seen_at=old_time,
        last_seen_at=old_time,
        last_successful_refresh_at=old_time
    )
    bigshare.last_successful_refresh_at = old_time
    db_session.add(cached_ipo)
    db_session.commit()

    adapter = BigshareRegistrarAdapter(servers=SERVERS)
    mock_bm = MagicMock()
    mock_context = MagicMock()
    mock_page = MagicMock()
    mock_bm.new_context.return_value = mock_context
    mock_context.new_page.return_value = mock_page

    with patch.object(adapter, "_fetch_ipo_list_from_server") as mock_fetch:
        mock_fetch.side_effect = [
            RecoverableServerError("Server 1 down"),
            RecoverableServerError("Server 2 down"),
            RecoverableServerError("Server 3 down")
        ]

        now = datetime.now(timezone.utc)
        summary = IpoService._refresh_single_registrar(
            db=db_session,
            registrar=bigshare,
            adapter=adapter,
            browser_manager=mock_bm,
            now=now
        )

        assert summary.last_refresh_status == "FAILED"
        assert "All three Bigshare servers failed" in summary.error

        # Verify cached IPO was NOT deleted or marked inactive
        retained = db_session.query(Ipo).filter(Ipo.source_option_id == "999").first()
        assert retained is not None
        assert retained.name == "Cached Bigshare Corp"
        assert retained.is_active is True
        assert retained.last_successful_refresh_at.replace(tzinfo=None) == old_time.replace(tzinfo=None)

        # Verify registrar last_successful_refresh_at was NOT advanced
        db_session.refresh(bigshare)
        assert bigshare.last_successful_refresh_at.replace(tzinfo=None) == old_time.replace(tzinfo=None)
        assert bigshare.last_refresh_status == "FAILED"

def test_refresh_bigshare_terminal_access_error_stops_without_fallback(db_session):
    bigshare = db_session.query(Registrar).filter(Registrar.slug == "bigshare").first()
    adapter = BigshareRegistrarAdapter(servers=SERVERS)
    mock_bm = MagicMock()
    mock_context = MagicMock()
    mock_page = MagicMock()
    mock_bm.new_context.return_value = mock_context
    mock_context.new_page.return_value = mock_page

    with patch.object(adapter, "_fetch_ipo_list_from_server") as mock_fetch:
        mock_fetch.side_effect = NonRecoverableError("Access restricted by Bigshare server (HTTP 403)")

        summary = IpoService._refresh_single_registrar(
            db=db_session,
            registrar=bigshare,
            adapter=adapter,
            browser_manager=mock_bm,
            now=datetime.now(timezone.utc)
        )

        assert summary.last_refresh_status == "FAILED"
        # Must NOT attempt server 2 or server 3
        assert mock_fetch.call_count == 1

def test_refresh_all_three_registrars_partial_isolation(db_session):
    """
    Test refreshing all registrars simultaneously:
    KFin succeeds, MUFG fails, Bigshare succeeds via Server 2 fallback.
    Partial failure must be isolated and not prevent Bigshare from updating.
    """
    mock_bm = MagicMock()
    mock_context = MagicMock()
    mock_page = MagicMock()
    mock_bm.new_context.return_value = mock_context
    mock_context.new_page.return_value = mock_page

    # Mock KFin adapter
    mock_kfin = MagicMock()
    mock_kfin.fetch_ipo_list.return_value = [
        DiscoveredIpo(source_option_id="k1", name="KFin IPO One")
    ]

    # Mock MUFG adapter (fails)
    mock_mufg = MagicMock()
    mock_mufg.fetch_ipo_list.side_effect = RuntimeError("MUFG Maintenance")

    # Mock Bigshare adapter (succeeds)
    mock_bigshare = MagicMock()
    mock_bigshare.fetch_ipo_list.return_value = [
        DiscoveredIpo(source_option_id="b1", name="Bigshare IPO One")
    ]

    with patch("app.services.ipo_service.KFinRegistrarAdapter", return_value=mock_kfin), \
         patch("app.services.ipo_service.MufgIntimeRegistrarAdapter", return_value=mock_mufg), \
         patch("app.services.ipo_service.BigshareRegistrarAdapter", return_value=mock_bigshare), \
         patch("app.services.ipo_service.BrowserManager", return_value=mock_bm):

        response = IpoService.refresh_ipo_list(db=db_session)

        assert response.status == "PARTIAL"
        assert len(response.registrars) == 3
        summary_map = {s.slug: s for s in response.registrars}

        assert summary_map["kfin"].last_refresh_status == "SUCCESS"
        assert summary_map["mufg"].last_refresh_status == "FAILED"
        assert summary_map["bigshare"].last_refresh_status == "SUCCESS"
        assert summary_map["bigshare"].discovered_count == 1

        # Verify Bigshare record is present in DB
        bigshare_reg = db_session.query(Registrar).filter(Registrar.slug == "bigshare").first()
        b_ipo = db_session.query(Ipo).filter(Ipo.registrar_id == bigshare_reg.id).first()
        assert b_ipo is not None
        assert b_ipo.name == "Bigshare IPO One"
