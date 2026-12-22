from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from zoneinfo import ZoneInfo


def create_scheduler(time_zone: str) -> AsyncIOScheduler:
    return AsyncIOScheduler(timezone=ZoneInfo(time_zone))

