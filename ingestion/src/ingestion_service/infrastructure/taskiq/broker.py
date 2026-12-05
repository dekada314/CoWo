from taskiq_aio_pika import AioPikaBroker, Queue

from ingestion_service.core.settings import get_settings

settings = get_settings()

broker = AioPikaBroker(
    url=settings.rabbit.url,
    qos=settings.pipeline.worker_concurrency,
    task_queues=[
        Queue(
            name=settings.pipeline.queue_name,
            arguments={
                "x-max-length": settings.pipeline.queue_max_messages,
                "x-overflow": "reject-publish",
            },
        )
    ],
    dead_letter_queue=Queue(
        name=f"{settings.pipeline.queue_name}.dead",
        arguments={
            "x-message-ttl": 60000,
            "x-max-length": 1000,
        },
    ),
)
