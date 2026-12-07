from taskiq import TaskiqScheduler
from taskiq.schedule_sources import LabelScheduleSource

from ingestion_service.core.logging import configure_logging
from ingestion_service.core.settings import get_settings
from ingestion_service.infrastructure.taskiq.broker import broker

configure_logging("scheduler", get_settings().logging)

scheduler = TaskiqScheduler(
    broker=broker,
    sources=[LabelScheduleSource(broker)],
)
