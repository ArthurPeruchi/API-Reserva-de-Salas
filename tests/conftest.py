import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "segredo-apenas-para-testes-com-32-bytes-ou-mais"

import pytest
from fastapi.testclient import TestClient
from app.main import create_app

@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())