"""Navigation structure shared by the sidebar, header and hub (Qt-free so it can be tested)."""
from __future__ import annotations

NAV_TITLES = {"home": "Home", "mypc": "My PC", "cpu": "My Processor", "gpu": "My Video Card", "ram": "My RAM",
              "storage": "My Storage", "net": "My Network", "whatchanged": "What Changed", "timeline": "Timeline",
              "investigate": "Investigate", "history": "History", "health": "Health History", "boot": "Boot History",
              "software": "Software", "services": "Services", "startup": "Startup", "drivers": "Drivers",
              "netconfig": "Network Configuration", "security": "Security", "snapshots": "Snapshots", "reports": "Reports",
              "diagnostics": "Diagnostics", "settings": "Settings", "search": "Search"}

BACK = {"cpu": "mypc", "gpu": "mypc", "ram": "mypc", "storage": "mypc", "net": "mypc", "mypc": "home", "history": "home",
        "search": "home", "health": "history", "boot": "history", "software": "history", "services": "history",
        "startup": "history", "drivers": "history", "netconfig": "history", "security": "history", "snapshots": "history",
        "diagnostics": "settings"}

SUBTITLES = {"mypc": "Simple View", "history": "Everything Rewind remembers", "whatchanged": "Start here when something feels different"}

# group key -> (label, [(child key, label)])  - a group opens its own page and also expands
GROUPS = {
    "mypc": ("My PC", [("cpu", "Processor"), ("gpu", "Video Card"), ("ram", "Memory"), ("storage", "Storage"), ("net", "Network")]),
    "history": ("History", [("health", "Health History"), ("boot", "Boot History"), ("software", "Software"), ("services", "Services"),
                            ("startup", "Startup"), ("drivers", "Drivers"), ("netconfig", "Network Config"), ("security", "Security"), ("snapshots", "Snapshots")]),
}
# Sidebar order: (section label or None, [item keys]) - item keys that are groups expand into their children
SIDEBAR = [(None, ["home"]), ("MAIN", ["mypc"]), ("CHANGES", ["whatchanged", "timeline", "investigate"]),
           ("ARCHIVE", ["history", "reports"]), ("APP", ["diagnostics", "settings"])]

HUB_ITEMS = [
    ("whatchanged", "What Changed", "Everything that changed recently, ranked by importance."),
    ("timeline", "Timeline", "Every recorded change in time order, with related changes grouped."),
    ("investigate", "Investigate", "Pick a problem and a time; see which changes line up with it."),
    ("health", "Health History", "CPU, memory and storage trends with change markers."),
    ("boot", "Boot History", "Start-up times and what changed between boots."),
    ("software", "Software", "Applications, versions, installs and updates."),
    ("services", "Services", "Background services and how they start."),
    ("startup", "Startup", "Programs that start with Windows (switch off/on, undoable)."),
    ("drivers", "Drivers", "Driver versions and when they changed."),
    ("netconfig", "Network Config", "Adapters, IP, DNS, gateway and proxy history."),
    ("security", "Security", "UAC, firewall, Defender policy, RDP and environment settings."),
    ("snapshots", "Snapshots", "Browse or compare saved states of your PC."),
    ("reports", "Reports", "Exported system change reports."),
]

# Every screen the app registers (must match ui/app.py)
SCREENS = ["home", "mypc", "cpu", "gpu", "ram", "storage", "net", "whatchanged", "timeline", "investigate", "history", "health",
           "boot", "software", "services", "startup", "drivers", "netconfig", "security", "snapshots", "reports", "diagnostics", "settings", "search"]
