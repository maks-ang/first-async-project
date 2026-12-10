import os, pytest
from app.cache import redis_client
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from httpx import AsyncClient, ASGITransport

from app.database import get_db
from app.main import app
from app.model import Application, User


@pytest.fixture
async def test_engine():
    database_url = os.environ["TEST_DATABASE_URL"]

    if make_url(database_url).database != "test_async_db":
        raise RuntimeError("Тесты должны использовать базу test_async_db")

    engine = create_async_engine(database_url)

    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
async def db_session(test_engine):
    async with test_engine.connect() as connection:
        transaction = await connection.begin()

        session = AsyncSession(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False
        )

        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


@pytest.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.fixture
async def auth_headers(client):
    await client.post("/auth/register", json={"email": "test@gmail.com", "password": "secret123"})
    login = await client.post("/auth/login", json={"email": "test@gmail.com", "password": "secret123"})
    return {
        "Authorization": f"Bearer {login.json()['access_token']}",
    }


@pytest.fixture
async def other_headers(client):
    await client.post("/auth/register", json={"email": "example@mail.com", "password": "example-pass-1"})
    login = await client.post("/auth/login", json={"email": "example@mail.com", "password": "example-pass-1"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.fixture
def application_payload():
    return {"customer_name": "Max", "phone": "123", "email": "blabla@gmail.com",
            "order_details": "test text for testing"}


@pytest.fixture
async def create_application(client, application_payload, auth_headers):
    response = await client.post("/applications", json=application_payload, headers=auth_headers)

    assert response.status_code == 201
    return response.json()


@pytest.fixture
def application_status(db_session, application_payload, auth_headers, client):
    async def create_application(**overrides):
        response = await client.post("/applications", json=application_payload, headers=auth_headers)
        application_id = response.json()["id"]
        application = await db_session.get(Application, application_id)
        application.status = overrides.get("status", "new")
        await db_session.flush()
        return application

    return create_application


@pytest.fixture
async def three_apps(client, application_payload, auth_headers):
    return [
        (await client.post("/applications", json=application_payload | {"customer_name": name}, headers=auth_headers)).json()
        for name in ("Max", "Mosk", "user")]


@pytest.fixture
async def demo_user(client):
    response = await client.post("/auth/register", json={"email": "test@mail.ru", "password": "secret123"})
    assert response.status_code == 201
    return response


@pytest.fixture
async def get_user(db_session):
    return await db_session.scalar(select(User).where(User.email == "test@mail.ru"))


@pytest.fixture(autouse=True)
async def cache_delete():
    await redis_client.flushdb()
    yield
    await redis_client.flushdb()
    await redis_client.aclose()


@pytest.fixture
def stop_db(client):
    def error():
        raise OperationalError("SELECT 1", {}, Exception("password=secret123"))

    app.dependency_overrides[get_db] = error
    yield
    app.dependency_overrides.pop(get_db, None)
