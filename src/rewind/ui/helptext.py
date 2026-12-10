"""Plain-language help text used by Tooltip Mode (no Qt imports, so it is unit-tested)."""
from __future__ import annotations

NAV_HELP = {
    "home": ("Home", "Your PC at a glance: live processor, memory, storage and network, plus shortcuts to Rewind's tools."),
    "mypc": ("My PC", "Live hardware readings for this computer. Open a component for details and a live chart."),
    "cpu": ("Processor", "How busy the CPU is right now, its speed, and which programs are using it."),
    "gpu": ("Video Card", "Graphics card load, memory and temperature (detailed sensors need an NVIDIA card)."),
    "ram": ("Memory", "How much memory is in use and which programs use the most."),
    "storage": ("Storage", "Space used on your drive and how fast it is reading and writing."),
    "net": ("Network", "Live upload and download speed, and totals since you started the PC."),
    "whatchanged": ("What Changed", "The most useful screen: everything that changed recently, ranked by importance. Start here when something feels different."),
    "timeline": ("Timeline", "Every recorded change in time order. Related changes are grouped into one activity, e.g. an app install."),
    "investigate": ("Investigate", "Tell Rewind what feels wrong and roughly when it started. It lines up the changes that happened around that time."),
    "history": ("History", "All of Rewind's history tools in one place: browse what was installed, what changed and how the PC behaved."),
    "health": ("Health History", "CPU, memory, boot time and disk trends over days or weeks, with markers where important changes happened."),
    "boot": ("Boot History", "How long each start-up took, and what changed between a normal boot and a slow one."),
    "software": ("Software", "Every application Rewind has seen: versions over time, install and update dates."),
    "services": ("Services", "Background Windows services: when they were created and how they start."),
    "startup": ("Startup", "Programs that start with Windows. You can switch entries off and back on (always undoable)."),
    "drivers": ("Drivers", "Device driver versions and when they changed."),
    "netconfig": ("Network Config", "Adapters, IP, DNS, gateway and proxy settings, and when they changed."),
    "security": ("Security", "Security-relevant settings Rewind watches (UAC, firewall profiles, Defender policy, Remote Desktop) and when they changed."),
    "diagnostics": ("Diagnostics", "Checks that every Rewind collector works on this PC, with timings and plain-language reasons for anything limited."),
    "snapshots": ("Snapshots", "Saved copies of your PC's state. Browse what the PC looked like at any snapshot, or compare two."),
    "reports": ("Reports", "System change reports you have exported (HTML, PDF, JSON, CSV)."),
    "settings": ("Settings", "How often Rewind checks, how long it keeps history, notifications, theme and diagnostics."),
    "search": ("Search", "Search everything Rewind knows: changes, applications, services, events and dates."),
}

GLOSSARY = {
    "utilization": ("Utilization", "How much of this component's capacity is being used right now. 100% means fully busy."),
    "utilized": ("Utilized", "The share of the component currently in use."),
    "clock speed": ("Clock speed", "How fast the processor is running right now. It speeds up under load and slows down to save power."),
    "base speed": ("Base speed", "The processor's rated speed. Under load it can run faster (boost)."),
    "sockets": ("Sockets", "Physical processor slots on the motherboard. Most PCs have one."),
    "logical processors": ("Logical processors", "Threads the processor can run at once. Often twice the number of cores."),
    "cores": ("Cores", "Independent processing units inside the CPU."),
    "overall status": ("Overall status", "Optimal = healthy. High load or Critical = it is working very hard right now."),
    "optimal": ("Optimal", "Nothing unusual: load is comfortably below its limit."),
    "high load": ("High load", "This component is busy (85-95%). Normal during games or big tasks, worth a look if the PC is idle."),
    "critical": ("Critical", "Almost fully used (95%+). Programs may feel slow."),
    "celsius": ("Temperature", "How hot the component is. Windows only exposes this with certain sensors; otherwise load is shown."),
    "temperature": ("Temperature", "How hot the component is. Sustained temperatures above ~85°C can cause throttling."),
    "% load": ("Load", "The percentage of time the component was busy over the last second."),
    "available": ("Available memory", "Memory that programs can use right now without swapping to disk."),
    "used": ("Used", "Amount currently in use."),
    "recent changes": ("Recent changes", "How many changes Rewind recorded for this component in the last 7 days. Click to see them."),
    "boot duration": ("Boot duration", "How long Windows took to start, measured by Windows itself after each restart."),
    "snapshot": ("Snapshot", "A saved record of your PC's state at one moment. Rewind compares snapshots to find changes."),
    "baseline": ("Baseline", "The first snapshot. It records how things are now; changes are reported from then on."),
    "correlation": ("Correlation score", "How strongly a change lines up with your problem (timing, type, size, persistence). It is not the probability that it caused it."),
    "strong": ("Strongly correlated", "70+ points: the change closely matches the problem's timing and type. Still not proof of cause."),
    "moderate": ("Moderately correlated", "45-69 points: worth checking."),
    "weak": ("Weakly correlated", "Below 45: probably unrelated, but listed for completeness."),
    "info": ("INFO", "Minor change; shown for completeness."),
    "low": ("LOW", "Small change such as an app update."),
    "medium": ("MEDIUM", "Worth knowing about: e.g. a new startup program or a driver update."),
    "high": ("HIGH", "Important: e.g. a new auto-start service or a DNS change."),
    "critical severity": ("CRITICAL", "Rare: several risk factors together, e.g. an unsigned auto-start program in a user-writable folder."),
    "uploading": ("Upload", "Data leaving your PC right now."),
    "downloading": ("Download", "Data arriving at your PC right now."),
    "expo/xmp": ("EXPO/XMP", "Memory overclock profile. Disabled means the memory runs at a safe default speed."),
}

BUTTON_HELP = {
    "investigate": "Compare your PC before and after the selected time and rank the changes that line up with it.",
    "disable": "Stop this program from starting with Windows. Nothing is deleted and you can undo it.",
    "enable": "Let this program start with Windows again.",
    "undo": "Restore the setting to how it was before Rewind's last action.",
    "export": "Save these findings as a report you can keep or share.",
    "take snapshot": "Record the PC's current state now. The first one becomes the baseline.",
    "start monitor": "Start Rewind's background watcher. It keeps taking snapshots after this window is closed.",
    "run diagnostics": "Check that every Rewind collector works on this PC and show timings and errors.",
    "mark all as reviewed": "Clear the NEW markers once you have looked at the changes.",
    "compare": "Show what is different between two snapshots.",
    "open": "Open the selected item.",
}


def match_glossary(text: str):
    """Explanation for a visible label. Exact labels always match; long sentences never do (avoids wrong hints)."""
    t = (text or "").strip().lower()
    if not t:
        return None
    if t in GLOSSARY:
        return GLOSSARY[t]
    if len(t) > 40:
        return None
    best = None
    for k, v in GLOSSARY.items():
        if len(k) >= 5 and k in t and (best is None or len(k) > len(best[0])):
            best = (k, v)
    return best[1] if best else None
