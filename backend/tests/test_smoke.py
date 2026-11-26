import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.main import app
from app.database import Base, get_db

@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)

def test_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["app"] == "Autos Colombia"

def test_parking_entry_exit_calculates_and_frees_cell(client):
    user = client.post("/api/users", json={"full_name":"Ana Pérez","document":"CC-1001"}).json()
    vehicle = client.post("/api/vehicles", json={"plate":"ABC123","vehicle_type":"carro","owner_id":user["id"]}).json()
    cell = client.post("/api/cells", json={"code":"A-01","cell_type":"carro"}).json()
    entry = client.post("/api/parking/entry", json={"vehicle_id":vehicle["id"],"cell_id":cell["id"]})
    assert entry.status_code == 201
    assert client.get("/api/cells").json()[0]["is_occupied"] is True
    duplicate = client.post("/api/parking/entry", json={"vehicle_id":vehicle["id"]})
    assert duplicate.status_code == 409
    exit_response = client.post(f"/api/parking/{entry.json()['id']}/exit", json={})
    assert exit_response.status_code == 200
    assert exit_response.json()["amount_cop"] > 0
    assert exit_response.json()["duration_minutes"] >= 1
    assert exit_response.json()["receipt_number"].startswith("AC-")
    assert client.get("/api/cells").json()[0]["is_occupied"] is False
    assert len(client.get("/api/parking/history").json()) == 1
    assert client.post(f"/api/parking/{entry.json()['id']}/exit", json={}).status_code == 409

def test_incident_can_be_linked_to_reporting_user(client):
    user = client.post("/api/users", json={"full_name":"Luis Gómez","document":"CC-1002"}).json()
    vehicle = client.post("/api/vehicles", json={"plate":"XYZ789"}).json()
    incident = client.post("/api/incidents", json={
        "vehicle_id":vehicle["id"], "reported_by_user_id":user["id"],
        "category":"seguridad", "description":"Rayón en puerta"
    })
    assert incident.status_code == 201
    assert incident.json()["reported_by_user_id"] == user["id"]
