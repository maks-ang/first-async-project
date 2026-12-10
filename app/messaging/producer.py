import aio_pika, json

from app import config


async def publish_notification(application_id: int, text: str, message_id: str) -> None:
    connection = await aio_pika.connect(f"amqp://guest:guest@{config.settings.rabbitmq_host}/", timeout=3)
    async with connection:
        channel = await connection.channel()
        await channel.declare_queue("applications", durable=True,
                                    arguments={"x-dead-letter-exchange": "trash",
                                               "x-dead-letter-routing-key": "applications"})
        message = aio_pika.Message(body=json.dumps({"application_id": application_id, "text": text}).encode(),
                                   message_id=message_id, delivery_mode=aio_pika.DeliveryMode.PERSISTENT)
        await channel.default_exchange.publish(message, routing_key="applications")
