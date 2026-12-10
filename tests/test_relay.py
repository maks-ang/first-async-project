import json, uuid
from app.model import Outbox
from app.messaging.relay import send_message


async def test_relay(db_session, monkeypatch):
    row = Outbox(payload=json.dumps({"application_id": 1, "text": "Заявка 1 создана"}), message_id=str(uuid.uuid4()))
    db_session.add(row)
    await db_session.commit()
    calls = []

    async def fake_publish(application_id, text, message_id):
        calls.append((application_id, text, message_id))

    monkeypatch.setattr("app.messaging.relay.publish_notification", fake_publish)

    assert await send_message(db_session) == 1
    await db_session.refresh(row)
    assert row.sent_at is not None
    assert len(calls) == 1
    assert calls[0] == (1, "Заявка 1 создана", row.message_id)


async def test_relay_fail(db_session, monkeypatch):
    row = Outbox(payload=json.dumps({"application_id": 1, "text": "Заявка 1 создана"}), message_id=str(uuid.uuid4()))
    db_session.add(row)
    await db_session.commit()

    async def broken(application_id, text, message_id):
        raise Exception("broker down")

    monkeypatch.setattr("app.messaging.relay.publish_notification", broken)

    assert await send_message(db_session) == 0
    assert row.sent_at is None
