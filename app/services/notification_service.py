from app.model import Notification
from sqlalchemy.dialects.postgresql import insert


async def save_notification(session, application_id, text, message_id):
    bd_insert = insert(Notification).values(application_id=application_id, message_id=message_id,
                                            text=text)
    bd_insert = bd_insert.on_conflict_do_nothing(index_elements=["message_id"])
    bd_insert = bd_insert.returning(Notification.id)
    result = await session.execute(bd_insert)
    notification_id = result.scalar_one_or_none()
    await session.commit()
    return notification_id
