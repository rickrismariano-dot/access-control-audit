import csv
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import audit  # noqa: E402
import run  # noqa: E402

E = audit.Event
HOLDERS = {
    "B1": audit.Cardholder("B1", "Active Person", "IT", "Active", None, False),
    "B2": audit.Cardholder("B2", "Left Person", "Ops", "Terminated", date(2026, 11, 1), False),
    "B3": audit.Cardholder("B3", "Night Tech", "IT", "Active", None, True),
}
DOORS = {("HQ", "Lobby"): audit.Door("Lobby", "HQ", "Lobby", False), ("HQ", "Server"): audit.Door("Server", "HQ", "Server room", True)}
t = datetime.fromisoformat


def test_terminated_badge_granted_is_high_denied_is_medium():
    ev = [E(t("2026-11-05 09:00"), "HQ", "Lobby", "B2", audit.GRANTED), E(t("2026-11-06 09:00"), "HQ", "Lobby", "B2", audit.DENIED),
          E(t("2026-10-30 09:00"), "HQ", "Lobby", "B2", audit.GRANTED)]
    sev = [f.severity for f in audit.rule_terminated(ev, HOLDERS, DOORS)]
    assert sev == ["High", "Medium"]


def test_unknown_badge_flagged():
    f = audit.rule_terminated([E(t("2026-11-05 09:00"), "HQ", "Lobby", "B404", audit.GRANTED)], HOLDERS, DOORS)
    assert f[0].rule == "Unknown badge"


def test_denied_burst_needs_three_in_ten_minutes():
    base = t("2026-11-05 22:00")
    near = [E(base.replace(minute=m), "HQ", "Server", "B1", audit.DENIED) for m in (0, 4, 9)]
    far = [E(base.replace(minute=m), "HQ", "Server", "B1", audit.DENIED) for m in (0, 6, 12)]
    assert len(audit.rule_denied_burst(near, HOLDERS, DOORS)) == 1
    assert audit.rule_denied_burst(far, HOLDERS, DOORS) == []


def test_after_hours_restricted_respects_approval():
    ev = [E(t("2026-11-04 23:00"), "HQ", "Server", "B1", audit.GRANTED), E(t("2026-11-04 23:00"), "HQ", "Server", "B3", audit.GRANTED),
          E(t("2026-11-04 23:00"), "HQ", "Lobby", "B1", audit.GRANTED), E(t("2026-11-04 14:00"), "HQ", "Server", "B1", audit.GRANTED)]
    f = audit.rule_after_hours_restricted(ev, HOLDERS, DOORS)
    assert [(x.badge_id, x.door) for x in f] == [("B1", "Server")]


def test_weekend_counts_as_after_hours():
    assert audit.is_after_hours(t("2026-11-07 11:00"))  # Saturday
    assert not audit.is_after_hours(t("2026-11-04 11:00"))


def test_forced_door_after_valid_badge_is_not_a_finding():
    ev = [E(t("2026-11-04 09:00:00"), "HQ", "Lobby", "B1", audit.GRANTED), E(t("2026-11-04 09:00:15"), "HQ", "Lobby", "", audit.FORCED),
          E(t("2026-11-04 03:00:00"), "HQ", "Server", "", audit.FORCED)]
    ev.sort(key=lambda e: e.ts)
    f = audit.rule_forced(ev, HOLDERS, DOORS)
    assert [x.door for x in f] == ["Server"]


def test_impossible_travel():
    ev = [E(t("2026-12-09 08:30"), "Pasig Warehouse", "Dock", "B1", audit.GRANTED), E(t("2026-12-09 08:50"), "Makati HQ", "Lobby", "B1", audit.GRANTED),
          E(t("2026-12-10 08:00"), "Pasig Warehouse", "Dock", "B3", audit.GRANTED), E(t("2026-12-10 09:00"), "Makati HQ", "Lobby", "B3", audit.GRANTED)]
    f = audit.rule_impossible_travel(ev, HOLDERS, DOORS)
    assert [x.badge_id for x in f] == ["B1"]


def test_dormant_ignores_terminated():
    ev = [E(t("2026-09-01 09:00"), "HQ", "Lobby", "B1", audit.GRANTED), E(t("2026-12-10 09:00"), "HQ", "Lobby", "B3", audit.GRANTED)]
    f = audit.rule_dormant(ev, HOLDERS, DOORS, date(2026, 12, 15))
    assert [x.badge_id for x in f] == ["B1"]


def test_held_open_hotspot_threshold():
    ev = [E(t("2026-11-04 10:00"), "HQ", "Lobby", "", audit.HELD)] * audit.HELD_OPEN_HOTSPOT
    assert len(audit.rule_held_open(ev, HOLDERS, DOORS)) == 1
    assert audit.rule_held_open(ev[:-1], HOLDERS, DOORS) == []


def test_sample_run_finds_every_planted_incident(tmp_path):
    findings = run.main(ROOT / "data", tmp_path, date(2026, 12, 15))
    rules = {f.rule for f in findings}
    assert {"Terminated badge used", "Repeated denials", "After-hours entry to restricted zone", "Door forced open",
            "Impossible travel", "Unknown badge", "Dormant badge", "Door held open often"} <= rules
    forced = [f for f in findings if f.rule == "Door forced open"]
    assert len(forced) == 2  # the REX misfire right after a valid badge is not counted
    assert (tmp_path / "report.html").exists()


def test_bad_rows_are_reported_not_fatal(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(ROOT / "data", data)
    with open(data / "events.csv", "a", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["yesterday", "HQ", "Lobby", "B1", audit.GRANTED])
        w.writerow(["2026-12-01 09:00:00", "HQ", "Lobby", "B1", "Teleported"])
    run.main(data, tmp_path / "out", date(2026, 12, 15))
    assert len((tmp_path / "out" / "input_issues.txt").read_text().splitlines()) == 2
