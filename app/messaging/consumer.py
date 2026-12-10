import json, aio_pika, asyncio
from app import config
from app.database import SessionLocal
from app.services.notification_service import save_notification

MAX_TRIES = 3


class TemporaryError(Exception):
    pass


async def work(message, channel):
    headers = message.headers or {}
    tries = headers.get("tries", 0)
    message_id = message.message_id
    print("количество попыток:", tries)
    try:
        data = json.loads(message.body)
        if data["text"] == "temp":
            raise TemporaryError()
        async with SessionLocal() as session:
            notification_id = await save_notification(session=session, application_id=data["application_id"],
                                                      text=data["text"], message_id=message_id, )
            print("повторная доставка", message.redelivered)
            if notification_id is None:
                print("дубликат")
            else:
                print("сообщение обработано:", data["text"])
    except TemporaryError:
        if tries + 1 < MAX_TRIES:
            retry = aio_pika.Message(body=message.body, headers={"tries": tries + 1}, message_id=message_id,
                                     delivery_mode=aio_pika.DeliveryMode.PERSISTENT)
            await channel.default_exchange.publish(retry, routing_key="applications")
            await message.ack()
        else:
            await message.nack(requeue=False)
    except Exception as e:
        print(e, message.redelivered)
        await message.nack(requeue=False)
    else:
        await message.ack()


async def main():
    connection = await aio_pika.connect_robust(f"amqp://guest:guest@{config.settings.rabbitmq_host}/", )
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=1)
    trash = await channel.declare_exchange("trash", aio_pika.ExchangeType.DIRECT, durable=True)
    dead = await channel.declare_queue("applications.dead", durable=True)
    await dead.bind(trash, routing_key="applications")
    queue = await channel.declare_queue("applications", durable=True,
                                        arguments={"x-dead-letter-exchange": "trash",
                                                   "x-dead-letter-routing-key": "applications"})
    async with queue.iterator() as messages:
        async for message in messages:
            await work(message, channel)


if __name__ == "__main__":
    asyncio.run(main())
