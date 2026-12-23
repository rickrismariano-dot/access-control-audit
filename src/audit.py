"""Access control audit: find risky patterns in a door event export.

Input is a vendor-neutral CSV that most access control systems can export
(timestamp, site, door, badge_id, event) plus a cardholder list and a door list.
Each rule returns findings with a severity, so a security team can work the
High items first. Thresholds are constants at the top of this file.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, asdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

DENIED_BURST = 3
DENIED_WINDOW = timedelta(minutes=10)
FORCED_GRACE = timedelta(seconds=30)
HELD_OPEN_HOTSPOT = 5
DORMANT_DAYS = 60
AFTER_HOURS = (time(20, 0), time(6, 0))
# Minimum travel time between sites. Missing pairs mean no check.
TRAVEL = {frozenset({"Makati HQ", "Pasig Warehouse"}): timedelta(minutes=45),
          frozenset({"Makati HQ", "Laguna Plant"}): timedelta(minutes=90),
          frozenset({"Pasig Warehouse", "Laguna Plant"}): timedelta(minutes=80)}
SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}

GRANTED, DENIED, FORCED, HELD = "Access Granted", "Access Denied", "Door Forced Open", "Door Held Open"
EVENTS = {GRANTED, DENIED, FORCED, HELD}


@dataclass
class Event:
    ts: datetime
    site: str
    door: str
    badge_id: str
    event: str


@dataclass
class Cardholder:
    badge_id: str
    name: str
    department: str
    status: str          # Active or Terminated
    end_date: date | None
    after_hours: bool


@dataclass
class Door:
    door: str
    site: str
    zone: str
    restricted: bool


@dataclass
class Finding:
    severity: str
    rule: str
    when: str
    site: str
    door: str
    badge_id: str
    name: str
    detail: str


def load(data: Path):
    issues = []
    events = []
    with open(data / "events.csv", newline="") as f:
        for n, r in enumerate(csv.DictReader(f), start=2):
            try:
                ev = Event(datetime.fromisoformat(r["timestamp"]), r["site"].strip(), r["door"].strip(), r["badge_id"].strip(), r["event"].strip())
            except (ValueError, KeyError):
                issues.append(f"events.csv line {n}: unreadable row")
                continue
            if ev.event not in EVENTS:
                issues.append(f"events.csv line {n}: unknown event type {ev.event!r}")
                continue
            events.append(ev)
    holders = {}
    with open(data / "cardholders.csv", newline="") as f:
        for r in csv.DictReader(f):
            holders[r["badge_id"]] = Cardholder(r["badge_id"], r["name"], r["department"], r["status"],
                                                date.fromisoformat(r["end_date"]) if r["end_date"] else None,
                                                r["after_hours"].strip().lower() in ("yes", "true", "1"))
    doors = {}
    with open(data / "doors.csv", newline="") as f:
        for r in csv.DictReader(f):
            doors[(r["site"], r["door"])] = Door(r["door"], r["site"], r["zone"], r["restricted"].strip().lower() in ("yes", "true", "1"))
    events.sort(key=lambda e: e.ts)
    return events, holders, doors, issues


def _name(holders, badge):
    h = holders.get(badge)
    return h.name if h else "Unknown badge"


def is_after_hours(ts: datetime) -> bool:
    start, end = AFTER_HOURS
    return ts.weekday() >= 5 or ts.time() >= start or ts.time() < end


def rule_terminated(events, holders, doors):
    out = []
    for e in events:
        h = holders.get(e.badge_id)
        if e.badge_id and h is None and e.event in (GRANTED, DENIED):
            out.append(Finding("High", "Unknown badge", e.ts.isoformat(sep=" "), e.site, e.door, e.badge_id, "Unknown badge",
                               f"{e.event} for a badge that is not in the cardholder list"))
        elif h and h.status == "Terminated" and h.end_date and e.ts.date() > h.end_date and e.event in (GRANTED, DENIED):
            sev = "High" if e.event == GRANTED else "Medium"
            out.append(Finding(sev, "Terminated badge used", e.ts.isoformat(sep=" "), e.site, e.door, e.badge_id, h.name,
                               f"{e.event} {(e.ts.date() - h.end_date).days} days after end date {h.end_date}"))
    return out


def rule_denied_burst(events, holders, doors):
    out, by_badge = [], defaultdict(list)
    for e in events:
        if e.event == DENIED:
            by_badge[e.badge_id].append(e)
    for badge, evs in by_badge.items():
        i = 0
        while i < len(evs):
            j = i
            while j + 1 < len(evs) and evs[j + 1].ts - evs[i].ts <= DENIED_WINDOW:
                j += 1
            if j - i + 1 >= DENIED_BURST:
                doors_hit = sorted({x.door for x in evs[i:j + 1]})
                out.append(Finding("Medium", "Repeated denials", evs[i].ts.isoformat(sep=" "), evs[i].site, ", ".join(doors_hit), badge,
                                   _name(holders, badge), f"{j - i + 1} denials in {int((evs[j].ts - evs[i].ts).total_seconds() // 60)} min"))
                i = j + 1
            else:
                i += 1
    return out


def rule_after_hours_restricted(events, holders, doors):
    out = []
    for e in events:
        d = doors.get((e.site, e.door))
        h = holders.get(e.badge_id)
        if e.event == GRANTED and d and d.restricted and is_after_hours(e.ts) and h and not h.after_hours:
            out.append(Finding("Medium", "After-hours entry to restricted zone", e.ts.isoformat(sep=" "), e.site, e.door, e.badge_id, h.name,
                               f"{d.zone}; cardholder has no after-hours approval"))
    return out


def rule_forced(events, holders, doors):
    out = []
    last_grant = {}
    for e in events:
        key = (e.site, e.door)
        if e.event == GRANTED:
            last_grant[key] = e.ts
        elif e.event == FORCED:
            g = last_grant.get(key)
            if g is None or e.ts - g > FORCED_GRACE:
                zone = doors[key].zone if key in doors else "unknown zone"
                out.append(Finding("High", "Door forced open", e.ts.isoformat(sep=" "), e.site, e.door, "", "",
                                   f"No valid badge in the {int(FORCED_GRACE.total_seconds())} s before; {zone}"))
    return out


def rule_held_open(events, holders, doors):
    counts = defaultdict(int)
    for e in events:
        if e.event == HELD:
            counts[(e.site, e.door)] += 1
    return [Finding("Low", "Door held open often", "", site, door, "", "", f"{n} held-open alarms; check closer or tailgating")
            for (site, door), n in sorted(counts.items(), key=lambda kv: -kv[1]) if n >= HELD_OPEN_HOTSPOT]


def rule_impossible_travel(events, holders, doors):
    out, last = [], {}
    for e in events:
        if e.event != GRANTED:
            continue
        prev = last.get(e.badge_id)
        if prev and prev.site != e.site:
            need = TRAVEL.get(frozenset({prev.site, e.site}))
            gap = e.ts - prev.ts
            if need and gap < need:
                out.append(Finding("High", "Impossible travel", e.ts.isoformat(sep=" "), e.site, e.door, e.badge_id, _name(holders, e.badge_id),
                                   f"Used at {prev.site} {int(gap.total_seconds() // 60)} min earlier; travel needs {int(need.total_seconds() // 60)} min. Possible shared or cloned badge"))
        last[e.badge_id] = e
    return out


def rule_dormant(events, holders, doors, as_of: date):
    last_use = {}
    for e in events:
        if e.event == GRANTED:
            last_use[e.badge_id] = e.ts.date()
    out = []
    for h in holders.values():
        if h.status != "Active":
            continue
        lu = last_use.get(h.badge_id)
        if lu is None or (as_of - lu).days >= DORMANT_DAYS:
            out.append(Finding("Low", "Dormant badge", "", "", "", h.badge_id, h.name,
                               "No entry in the export period" if lu is None else f"Last used {lu}"))
    return out


def run_all(events, holders, doors, as_of: date) -> list[Finding]:
    findings = []
    for rule in (rule_terminated, rule_denied_burst, rule_after_hours_restricted, rule_forced, rule_held_open, rule_impossible_travel):
        findings += rule(events, holders, doors)
    findings += rule_dormant(events, holders, doors, as_of)
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.rule, f.when))
    return findings


def write_findings(path: Path, findings: list[Finding]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(Finding.__dataclass_fields__))
        w.writeheader()
        for x in findings:
            w.writerow(asdict(x))
