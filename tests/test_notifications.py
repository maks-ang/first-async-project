from sqlalchemy import select
from app.model import Notification, Outbox
from app.services.notification_service import save_notification
import json


async def test_outbox_check(client, auth_headers, application_payload, db_session):
    response = await client.post("/applications", json=application_payload, headers=auth_headers)
    assert response.status_code == 201

    row = await db_session.scalar(select(Outbox))
    assert row is not None
    assert json.loads(row.payload) == {"application_id": response.json()["id"],
                                       "text": f"Заявка {response.json()["id"]} создана"}
    assert row.sent_at is None
    assert len(row.message_id) == 36


async def test_duplicate_notification(db_session, create_application):
    application_id = create_application["id"]
    first_check = await save_notification(session=db_session, application_id=application_id, text="test text",
                                    message_id="message_1")
    second_check = await save_notification(session=db_session, application_id=application_id, text="test text",
                                     message_id="message_1")
    rows = (await db_session.scalars(select(Notification).where(Notification.application_id == application_id))).all()

    assert first_check is not None
    assert second_check is None
    assert len(rows) == 1
