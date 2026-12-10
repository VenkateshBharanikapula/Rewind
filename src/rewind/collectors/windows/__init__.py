from rewind.collectors.windows.applications import ApplicationsCollector
from rewind.collectors.windows.drivers import DriversCollector
from rewind.collectors.windows.environment import EnvironmentCollector
from rewind.collectors.windows.eventlog import EventLogCollector
from rewind.collectors.windows.metrics import StorageCollector, SystemMetricsCollector
from rewind.collectors.windows.network import NetworkCollector
from rewind.collectors.windows.os_hw import OsCollector
from rewind.collectors.windows.processes import ProcessCollector
from rewind.collectors.windows.security import SecurityCollector
from rewind.collectors.windows.services import ServicesCollector
from rewind.collectors.windows.startup import StartupCollector
from rewind.collectors.windows.tasks import ScheduledTasksCollector


def default_collectors(event_log: bool = True):
    """The production collector set (Windows). Others report SKIPPED on non-Windows hosts."""
    cs = [
        OsCollector(), ApplicationsCollector(), ServicesCollector(), StartupCollector(), DriversCollector(),
        ScheduledTasksCollector(), NetworkCollector(), SecurityCollector(), EnvironmentCollector(),
        StorageCollector(), SystemMetricsCollector(), ProcessCollector(),
    ]
    if event_log:
        cs.append(EventLogCollector())
    return cs
