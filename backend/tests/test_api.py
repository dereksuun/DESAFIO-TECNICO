import json

import app as app_module


def test_login_invalid_credentials_returns_401(client):
    response = client.post('/auth/login', json={'username': 'admin', 'password': 'senha-invalida'})

    assert response.status_code == 401
    assert response.get_json() == {'error': 'credenciais inválidas'}


def test_products_requires_jwt(client):
    response = client.get('/products')

    assert response.status_code == 401


def test_create_product_invalid_payload_returns_400(client, auth_headers):
    response = client.post(
        '/products',
        headers=auth_headers,
        json={'nome': '', 'marca': 'Marca X', 'valor': 10.50},
    )

    assert response.status_code == 400
    assert response.get_json() == {'error': 'nome é obrigatório'}


def test_create_product_enqueues_and_returns_202(client, auth_headers, monkeypatch):
    captured = {}

    class FakeRedisClient:
        def rpush(self, key, value):
            captured['key'] = key
            captured['value'] = value

    monkeypatch.setattr(app_module, 'redis_client', FakeRedisClient())

    response = client.post(
        '/products',
        headers=auth_headers,
        json={'nome': 'Mouse', 'marca': 'Marca Y', 'valor': 59.90},
    )

    assert response.status_code == 202
    assert response.get_json() == {'status': 'enqueued'}

    assert captured['key'] == 'products_queue'
    message = json.loads(captured['value'])
    assert message['op'] == 'create'
    assert message['data'] == {'nome': 'Mouse', 'marca': 'Marca Y', 'valor': 59.9}
    assert 'ts' in message
