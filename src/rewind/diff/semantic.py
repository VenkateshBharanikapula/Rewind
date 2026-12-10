"""Turn structural changes into sentences a human would write."""
from __future__ import annotations

from typing import Callable

from rewind.core.constants import ENTITY_SINGULAR
from rewind.domain.models import Change, FieldChange
from rewind.normalization.normalizers import version_tuple


def _fc(c: Change) -> dict[str, FieldChange]:
    return {f.field: f for f in c.field_changes}


def _show(v) -> str:
    if v is None or v == "" or v == []:
        return "(none)"
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v) or "(none)"
    if isinstance(v, bool):
        return "yes" if v else "no"
    return str(v)


def _generic_modified(c: Change, skip: set[str] | None = None) -> str:
    parts = [f"{f.field.replace('_', ' ')} {_show(f.old)} → {_show(f.new)}"
             for f in c.field_changes if not skip or f.field not in skip]
    label = ENTITY_SINGULAR.get(c.entity_type, "item")
    return f"{c.display_name} ({label}) changed: " + "; ".join(parts) + "."


def _app(c: Change) -> str:
    a = c.attrs
    if c.change_type == "added":
        extra = " ".join(x for x in (f"version {a['version']}" if a.get("version") else "",
                                     f"from {a['publisher']}" if a.get("publisher") else "") if x)
        return f"Application installed: {c.display_name}" + (f" ({extra})" if extra else "") + "."
    if c.change_type == "removed":
        v = f" {a['version']}" if a.get("version") else ""
        return f"Application uninstalled: {c.display_name}{v}."
    f = _fc(c)
    if "version" in f:
        old, new = f["version"].old or "unknown", f["version"].new or "unknown"
        direction = "downgraded" if version_tuple(new) and version_tuple(new) < version_tuple(old) else "updated"
        return f"{c.display_name} {direction} from version {old} to version {new}."
    return _generic_modified(c)


def _service(c: Change) -> str:
    a = c.attrs
    if c.change_type == "added":
        return (f"Service created: {c.display_name}, startup {a.get('start_type', 'unknown')}"
                + (f", runs {a['executable']}" if a.get("executable") else "") + ".")
    if c.change_type == "removed":
        return f"Service removed: {c.display_name}."
    f = _fc(c)
    if "start_type" in f:
        return (f"{c.display_name} changed from {f['start_type'].old} startup "
                f"to {f['start_type'].new} startup.")
    if "executable" in f or "command" in f:
        return f"{c.display_name} now runs a different program: {_show((f.get('executable') or f['command']).new)}."
    return _generic_modified(c)


def _startup(c: Change) -> str:
    a = c.attrs
    if c.change_type == "added":
        return f"Startup entry added: {c.display_name} ({a.get('location', '')}) → {a.get('executable') or a.get('command', '')}."
    if c.change_type == "removed":
        return f"Startup entry removed: {c.display_name} ({a.get('location', '')})."
    f = _fc(c)
    if "state" in f:
        return f"Startup entry {c.display_name} was {'enabled' if f['state'].new == 'enabled' else 'disabled'}."
    return _generic_modified(c)


def _driver(c: Change) -> str:
    a = c.attrs
    if c.change_type == "added":
        return f"Driver installed: {c.display_name} {a.get('version', '')} ({a.get('provider', '')}).".replace("  ", " ")
    if c.change_type == "removed":
        return f"Driver removed: {c.display_name}."
    f = _fc(c)
    if "version" in f:
        return f"Driver for {c.display_name} changed from version {f['version'].old} to {f['version'].new}."
    return _generic_modified(c)


def _task(c: Change) -> str:
    a = c.attrs
    if c.change_type == "added":
        trig = f", triggers: {', '.join(a['triggers'])}" if a.get("triggers") else ""
        return f"Scheduled task added: {a.get('path', '')}{c.display_name}{trig}."
    if c.change_type == "removed":
        return f"Scheduled task removed: {c.display_name}."
    f = _fc(c)
    if "enabled" in f:
        return f"Scheduled task {c.display_name} was {'enabled' if f['enabled'].new else 'disabled'}."
    return _generic_modified(c)


def _adapter(c: Change) -> str:
    if c.change_type == "added":
        return f"Network adapter appeared: {c.display_name}."
    if c.change_type == "removed":
        return f"Network adapter disappeared: {c.display_name}."
    f = _fc(c)
    if "status" in f:
        return f"Network adapter {c.display_name} went {f['status'].new}."
    return _generic_modified(c)


def _netcfg(c: Change) -> str:
    a = c.attrs
    iface = a.get("interface", c.display_name)
    if c.change_type != "modified":
        return f"Network configuration {'added' if c.change_type == 'added' else 'removed'}: {c.display_name}."
    f = _fc(c)
    msgs = []
    if "dns_servers" in f:
        msgs.append(f"DNS servers on {iface} changed from {_show(f['dns_servers'].old)} to {_show(f['dns_servers'].new)}")
    if "gateway" in f:
        msgs.append(f"default gateway on {iface} changed from {_show(f['gateway'].old)} to {_show(f['gateway'].new)}")
    if "dhcp" in f:
        msgs.append(f"{iface} switched to {'automatic (DHCP)' if f['dhcp'].new else 'a manual'} IP configuration")
    if "ip_address" in f and "dhcp" not in f:
        msgs.append(f"IP address on {iface} changed from {_show(f['ip_address'].old)} to {_show(f['ip_address'].new)}")
    if "proxy_enabled" in f:
        msgs.append(f"system proxy was {'enabled' if f['proxy_enabled'].new else 'disabled'}")
    if "proxy_server" in f:
        msgs.append(f"proxy server changed from {_show(f['proxy_server'].old)} to {_show(f['proxy_server'].new)}")
    if "auto_config_url" in f:
        msgs.append("proxy auto-config script changed")
    if not msgs:
        return _generic_modified(c)
    text = "; ".join(msgs)
    return text[0].upper() + text[1:] + "."


def _env(c: Change) -> str:
    a = c.attrs
    if c.change_type == "added":
        return f"Environment variable added: {c.display_name}."
    if c.change_type == "removed":
        return f"Environment variable removed: {c.display_name}."
    f = _fc(c)
    if "value" in f and str(a.get("name", "")).lower() == "path":
        old = [p for p in str(f["value"].old or "").split(";") if p]
        new = [p for p in str(f["value"].new or "").split(";") if p]
        added, removed = [p for p in new if p not in old], [p for p in old if p not in new]
        bits = ([f"added {', '.join(added)}"] if added else []) + ([f"removed {', '.join(removed)}"] if removed else [])
        return f"PATH ({a.get('scope')}) changed: {'; '.join(bits) or 'order changed'}."
    return f"Environment variable {c.display_name} changed value."


def _security(c: Change) -> str:
    f = _fc(c)
    if "value" in f:
        return f"Security setting '{c.display_name}' changed from {_show(f['value'].old)} to {_show(f['value'].new)}."
    return _generic_modified(c)


def _os(c: Change) -> str:
    f = _fc(c)
    if "build" in f or "display_version" in f or "ubr" in f:
        a = c.attrs
        return (f"Windows updated to {a.get('product_name', 'Windows')} {a.get('display_version', '')} "
                f"(build {a.get('build')}.{a.get('ubr', 0)}).").replace("  ", " ")
    return _generic_modified(c)


def _storage(c: Change) -> str:
    if c.change_type == "added":
        return f"Storage volume appeared: {c.display_name}."
    if c.change_type == "removed":
        return f"Storage volume removed: {c.display_name}."
    return _generic_modified(c)


_DESCRIBERS: dict[str, Callable[[Change], str]] = {
    "application": _app, "service": _service, "startup": _startup, "driver": _driver,
    "scheduled_task": _task, "network_adapter": _adapter, "network_config": _netcfg,
    "environment": _env, "security": _security, "os": _os, "storage_volume": _storage,
}


def describe(change: Change) -> str:
    fn = _DESCRIBERS.get(change.entity_type)
    if fn:
        return fn(change)
    if change.change_type == "added":
        return f"{ENTITY_SINGULAR.get(change.entity_type, 'Item').capitalize()} added: {change.display_name}."
    if change.change_type == "removed":
        return f"{ENTITY_SINGULAR.get(change.entity_type, 'Item').capitalize()} removed: {change.display_name}."
    return _generic_modified(change)
