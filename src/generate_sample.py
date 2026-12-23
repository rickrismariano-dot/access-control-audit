"""Write a made-up 90-day door event export (Sep 17 to Dec 15, 2026) with planted incidents."""
from __future__ import annotations

import csv
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START, END = date(2026, 9, 17), date(2026, 12, 15)
DOORS = [("Makati HQ", "Main Lobby", "Lobby", "no"), ("Makati HQ", "Office 5F", "Office", "no"), ("Makati HQ", "Server Room", "IT server room", "yes"),
         ("Makati HQ", "Finance Vault", "Cash room", "yes"), ("Makati HQ", "Fire Exit 5F", "Stairwell", "no"),
         ("Pasig Warehouse", "Dock Gate", "Loading dock", "no"), ("Pasig Warehouse", "Stock Cage", "High-value stock", "yes"),
         ("Laguna Plant", "Plant Entry", "Production", "no"), ("Laguna Plant", "Control Room", "Control room", "yes")]
FIRST = ["Abby", "Benj", "Cha", "Dex", "Elle", "Fred", "Gab", "Hazel", "Ian", "Joy", "Kris", "Lara", "Migs", "Nina", "Oscar", "Pat", "Rica", "Sid", "Toni", "Vic"]
LAST = ["Alonzo", "Briones", "Cabrera", "Domingo", "Evangelista", "Fajardo", "Gomez", "Hidalgo", "Ignacio", "Jimenez", "Katigbak", "Lopez"]


def main(seed: int = 11) -> None:
    rng = random.Random(seed)
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    holders, used = [], set()
    for i in range(1, 81):
        while (name := f"{rng.choice(FIRST)} {rng.choice(LAST)}") in used:
            pass
        used.add(name)
        dept = "IT" if i <= 6 else "Finance" if i <= 14 else "Warehouse" if i <= 40 else "Production" if i <= 55 else "Office"
        holders.append({"badge_id": f"B{10000 + i}", "name": name, "department": dept, "status": "Active", "end_date": "",
                        "after_hours": "yes" if i <= 3 or dept == "Production" else "no"})
    # Five leavers; two of their badges were never disabled.
    for i in (20, 33, 47, 61, 72):
        holders[i - 1]["status"] = "Terminated"
        holders[i - 1]["end_date"] = (END - timedelta(days=rng.randint(30, 70))).isoformat()
    for f, rows in (("cardholders.csv", holders), ("doors.csv", [dict(zip(["site", "door", "zone", "restricted"], d)) for d in DOORS])):
        with open(data / f, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    home = {"IT": "Makati HQ", "Finance": "Makati HQ", "Office": "Makati HQ", "Warehouse": "Pasig Warehouse", "Production": "Laguna Plant"}
    entry = {"Makati HQ": ["Main Lobby", "Office 5F"], "Pasig Warehouse": ["Dock Gate"], "Laguna Plant": ["Plant Entry"]}
    ev = []
    add = lambda ts, site, door, badge, e: ev.append((ts.strftime("%Y-%m-%d %H:%M:%S"), site, door, badge, e))
    dormant = {"B10052", "B10078", "B10009"}
    d = START
    while d <= END:
        for h in holders:
            b = h["badge_id"]
            if h["status"] == "Terminated" and d > date.fromisoformat(h["end_date"]):
                continue
            if b in dormant and d > START + timedelta(days=12):
                continue
            weekend = d.weekday() >= 5
            if (weekend and h["department"] != "Production") or rng.random() < 0.06:
                continue
            site = home[h["department"]]
            t = datetime.combine(d, time(7 if h["department"] == "Production" else 8)) + timedelta(minutes=rng.randint(-40, 50))
            for door in entry[site]:
                add(t, site, door, b, "Access Granted")
                t += timedelta(seconds=rng.randint(20, 120))
            if h["department"] == "IT" and rng.random() < 0.4:
                add(t + timedelta(hours=rng.randint(1, 6)), site, "Server Room", b, "Access Granted")
            if h["department"] == "Finance" and rng.random() < 0.3:
                add(t + timedelta(hours=rng.randint(1, 6)), site, "Finance Vault", b, "Access Granted")
            if h["department"] == "Warehouse" and rng.random() < 0.25:
                add(t + timedelta(hours=rng.randint(1, 6)), site, "Stock Cage", b, "Access Granted")
            if rng.random() < 0.02:  # ordinary mistakes: one denial
                add(t + timedelta(hours=2), site, rng.choice([x[1] for x in DOORS if x[0] == site]), b, "Access Denied")
        # Background door alarms
        if rng.random() < 0.35:
            add(datetime.combine(d, time(rng.randint(9, 17), rng.randint(0, 59))), "Pasig Warehouse", "Dock Gate", "", "Door Held Open")
        if rng.random() < 0.08:
            add(datetime.combine(d, time(rng.randint(9, 17), rng.randint(0, 59))), "Makati HQ", "Fire Exit 5F", "", "Door Held Open")
        d += timedelta(days=1)

    # Planted incidents
    term = [h for h in holders if h["status"] == "Terminated"]
    for h in term[:2]:  # badge never disabled, still used
        when = datetime.combine(date.fromisoformat(h["end_date"]) + timedelta(days=rng.randint(5, 20)), time(19, 42))
        add(when, home[h["department"]], entry[home[h["department"]]][0], h["badge_id"], "Access Granted")
    add(datetime(2026, 12, 3, 21, 5), "Makati HQ", "Main Lobby", term[2]["badge_id"], "Access Denied")
    for k in range(5):  # someone trying the server room
        add(datetime(2026, 11, 18, 22, 14) + timedelta(seconds=70 * k), "Makati HQ", "Server Room", "B10067", "Access Denied")
    add(datetime(2026, 12, 6, 23, 31), "Makati HQ", "Server Room", "B10005", "Access Granted")  # IT, no after-hours approval
    add(datetime(2026, 11, 29, 2, 10), "Pasig Warehouse", "Stock Cage", "B10031", "Access Granted")
    add(datetime(2026, 10, 24, 3, 2), "Pasig Warehouse", "Stock Cage", "", "Door Forced Open")
    add(datetime(2026, 12, 11, 12, 15), "Makati HQ", "Fire Exit 5F", "", "Door Forced Open")
    add(datetime(2026, 11, 5, 9, 0, 5), "Makati HQ", "Office 5F", "B10062", "Access Granted")
    add(datetime(2026, 11, 5, 9, 0, 20), "Makati HQ", "Office 5F", "", "Door Forced Open")  # REX misfire after a valid badge: not a finding
    add(datetime(2026, 12, 9, 8, 30), "Pasig Warehouse", "Dock Gate", "B10024", "Access Granted")  # cloned badge
    add(datetime(2026, 12, 9, 8, 52), "Makati HQ", "Main Lobby", "B10024", "Access Granted")
    add(datetime(2026, 12, 1, 10, 0), "Makati HQ", "Main Lobby", "B99999", "Access Granted")  # not in cardholder list
    ev.sort()
    with open(data / "events.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["timestamp", "site", "door", "badge_id", "event"])
        w.writerows(ev)
    print(f"wrote {len(holders)} cardholders, {len(DOORS)} doors, {len(ev)} events")


if __name__ == "__main__":
    main()
