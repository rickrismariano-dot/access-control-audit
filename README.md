# Access Control Audit

A Python tool that reads a door event export from an access control system and flags the patterns a security team should look at, ranked High, Medium and Low. It works on a vendor-neutral CSV (timestamp, site, door, badge, event) that most platforms can export from their reporting module, plus a cardholder list and a door list.

![Report screenshot](screenshot.png)

## Rules
| Severity | Rule | What it catches |
|---|---|---|
| High | Terminated badge used | A badge granted entry after the holder's end date (badge never disabled). Denied attempts are Medium. |
| High | Unknown badge | Activity from a badge that is not in the cardholder list |
| High | Door forced open | A forced-door alarm with no valid badge in the 30 seconds before. Alarms right after a valid badge (a request-to-exit or door contact issue) are left out. |
| High | Impossible travel | The same badge granted at two sites faster than anyone can travel between them, a sign of a shared or cloned card |
| Medium | After-hours entry to restricted zone | Entry to a restricted door between 20:00 and 06:00 or on weekends by someone without after-hours approval |
| Medium | Repeated denials | 3 or more denials for one badge within 10 minutes (probing a door or a wrong access level) |
| Low | Door held open often | Doors with 5+ held-open alarms: a bad closer or tailgating |
| Low | Dormant badge | Active badges with no entry for 60+ days: candidates to disable |

Thresholds, after-hours times and site travel times are constants at the top of `src/audit.py`.

## Sample run
90 days of made-up events (7,889 rows, 80 cardholders, 9 doors, 3 sites) with planted incidents. The audit found 6 High, 4 Medium and 5 Low items, including two former employees whose badges still opened the warehouse dock gate, a probable cloned badge used at Pasig and Makati 9 minutes apart, and someone trying the server room door 5 times in 4 minutes at night. A request-to-exit misfire right after a valid badge was correctly ignored.

## Run it
```
python src/generate_sample.py   # writes data/*.csv
python src/run.py               # writes output/findings.csv, output/report.html
pytest -q                       # 11 tests
```
Bad rows in the export (unreadable timestamps, unknown event types) are listed in `output/input_issues.txt` and do not stop the run.

## Using a real export
Map your system's event export to these columns: `timestamp, site, door, badge_id, event`, with events named `Access Granted`, `Access Denied`, `Door Forced Open` and `Door Held Open`. Export the cardholder list with `badge_id, name, department, status, end_date, after_hours`, and list doors with `site, door, zone, restricted`. Keep exports with real names inside the company.

## Tests
11 pytest tests cover each rule's edge (granted vs denied, inside vs outside the 10 minute window, approved vs unapproved after-hours, weekends, a forced alarm right after a valid badge, travel time per site pair, dormant vs terminated, the held-open threshold), a full sample run that must find every planted incident, and bad input rows. GitHub Actions runs them on every push.

All people, badges and events are made up.

Author: Rickris Mariano. License: MIT.
