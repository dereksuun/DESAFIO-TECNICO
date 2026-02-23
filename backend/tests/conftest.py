import os
import sys
from pathlib import Path

import pytest

os.environ['TESTING'] = '1'
os.environ['JWT_SECRET_KEY'] = 'test-secret-key-with-32-plus-chars'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as app_module


@pytest.fixture(autouse=True)
def reset_database():
    app_module.Base.metadata.drop_all(bind=app_module.engine)
    app_module.Base.metadata.create_all(bind=app_module.engine)
    app_module.seed_admin_user()
    yield


@pytest.fixture
def client():
    with app_module.app.test_client() as test_client:
        yield test_client


@pytest.fixture
def auth_headers(client):
    response = client.post('/auth/login', json={'username': 'admin', 'password': 'admin123'})
    token = response.get_json()['access_token']
    return {'Authorization': f'Bearer {token}'}
