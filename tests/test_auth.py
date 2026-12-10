import logging

from app.routers.auth import password_hasher


async def test_wrong_password(client, demo_user):
    login = await client.post("/auth/login", json={"email": "test@mail.ru", "password": "blablabla"})
    assert login.status_code == 401
    assert login.json()['detail'] == 'неверный email или пароль'


async def test_wrong_email(client, demo_user):
    login = await client.post("/auth/login", json={"email": "random@mail.com", "password": "secret123"})
    assert login.status_code == 401
    assert login.json()['detail'] == 'неверный email или пароль'


async def test_secret_password(demo_user, get_user):
    assert 'secret123' not in demo_user.text
    assert password_hasher.verify('secret123', get_user.password_hash)
    assert get_user.password_hash.startswith('$argon2id$')


async def test_login_no_password(client, demo_user, caplog):
    with caplog.at_level(logging.WARNING):
        login = await client.post("/auth/login", json={"email": "example@gmail.com", "password": "secret123"})

    assert login.status_code == 401
    assert caplog.records
    assert "secret123" not in caplog.text
