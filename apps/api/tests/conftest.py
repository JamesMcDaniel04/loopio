import os
from collections.abc import Generator

os.environ["DATABASE_URL"] = "sqlite:///./test_loopforge.db"
os.environ["CELERY_ALWAYS_EAGER"] = "true"
os.environ["CREDENTIAL_MASTER_KEY"] = "test-master-key"

import pytest
from fastapi.testclient import TestClient

from loopforge.database import Base, engine
from loopforge.main import app


@pytest.fixture(autouse=True)
def clean_database() -> Generator[None, None, None]:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client
