"""
Integration tests for FastAPI REST endpoints.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker
from app.main import app
from app.database import Base, get_db
from app.security import session_store
from app.services.encryption_service import encryption_service
from app.services.ipo_service import IpoService

# Test database using StaticPool so all threads/sessions share the in-memory database
test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    encryption_service.initialize_keys(allow_create=True)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    IpoService.initialize_registrars(db)
    db.close()
    yield
    Base.metadata.drop_all(bind=test_engine)

@pytest.fixture
def client():
    return TestClient(app)

@pytest.fixture
def auth_headers():
    token = session_store.create_session()
    return {"X-Session-Token": token}

def test_health_check(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["binding"] == "127.0.0.1"

def test_passwordless_access_allowed(client):
    # Without any token or headers, request to /api/pans must return 200 in passwordless mode
    res = client.get("/api/pans")
    assert res.status_code == 200

def test_pan_crud_workflow(client, auth_headers):
    # 1. Create PAN profile
    payload = {"display_name": "Test Trader", "pan": "ABCDE1234F"}
    res = client.post("/api/pans", json=payload, headers=auth_headers)
    assert res.status_code == 201
    data = res.json()
    assert data["display_name"] == "Test Trader"
    assert data["masked_pan"] == "ABCDE••••F"
    assert "pan" not in data # Plaintext must NEVER be returned
    profile_id = data["id"]

    # 2. Duplicate PAN detection (same PAN)
    dup_res = client.post("/api/pans", json={"display_name": "Clone", "pan": "ABCDE1234F"}, headers=auth_headers)
    assert dup_res.status_code == 400
    assert "already exists" in dup_res.json()["detail"]

    # 3. List PAN profiles
    list_res = client.get("/api/pans", headers=auth_headers)
    assert list_res.status_code == 200
    profiles = list_res.json()
    assert len(profiles) >= 1
    assert any(p["id"] == profile_id for p in profiles)

    # 3b. Read single profile details with decrypted PAN
    detail_res = client.get(f"/api/pans/{profile_id}", headers=auth_headers)
    assert detail_res.status_code == 200
    detail_data = detail_res.json()
    assert detail_data["pan"] == "ABCDE1234F"
    assert detail_data["masked_pan"] == "ABCDE••••F"

    # 4. Update PAN profile display name
    patch_res = client.patch(f"/api/pans/{profile_id}", json={"display_name": "Renamed Trader"}, headers=auth_headers)
    assert patch_res.status_code == 200
    assert patch_res.json()["display_name"] == "Renamed Trader"

    # 4b. Update PAN number itself
    patch_pan_res = client.patch(
        f"/api/pans/{profile_id}",
        json={"pan": "XYZPK9876Q", "is_active": False},
        headers=auth_headers
    )
    assert patch_pan_res.status_code == 200
    updated_data = patch_pan_res.json()
    assert updated_data["masked_pan"] == "XYZPK••••Q"
    assert updated_data["is_active"] is False

    # 4c. Create a second profile and test duplicate PAN check on update
    p2_res = client.post("/api/pans", json={"display_name": "Second Trader", "pan": "ABCDE1234F"}, headers=auth_headers)
    assert p2_res.status_code == 201
    p2_id = p2_res.json()["id"]

    # Try updating profile_id's PAN to ABCDE1234F (which p2 now has)
    dup_edit = client.patch(f"/api/pans/{profile_id}", json={"pan": "ABCDE1234F"}, headers=auth_headers)
    assert dup_edit.status_code == 400
    assert "already exists" in dup_edit.json()["detail"]

    # Cleanup p2
    client.delete(f"/api/pans/{p2_id}", headers=auth_headers)

    # 5. Delete PAN profile
    del_res = client.delete(f"/api/pans/{profile_id}", headers=auth_headers)
    assert del_res.status_code == 200

def test_csv_export_masking(client, auth_headers):
    res = client.get("/api/history/export", headers=auth_headers)
    assert res.status_code == 200
    content = res.text
    assert "Masked PAN" in content
    # Ensure header does NOT say "Plaintext PAN"
    assert "Plaintext" not in content
