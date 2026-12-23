# Access Control Audit

**Type:** Security analytics tool (Python, pytest, GitHub Actions)

**Problem:** Access control systems log every badge swipe and alarm, but few teams read those logs until after an incident. Badges of people who left stay active, forced-door alarms get acknowledged without a look, and a cloned card can go unnoticed for months.

**What I built:** A tool that reads a vendor-neutral door event export, a cardholder list and a door list, and runs eight rules: terminated or unknown badges in use, forced doors with no valid badge before them, impossible travel between sites, after-hours entries to restricted zones without approval, repeated denials, doors that are often held open, and dormant badges to disable. Findings are ranked High, Medium and Low in a CSV and a one-page report. Every rule has edge-case tests, and a full sample run must catch every planted incident.

**Result on the sample data:** Out of 7,889 events over 90 days it raised 15 findings, including two former employees whose badges still opened a warehouse gate, a likely cloned badge used at two sites 9 minutes apart, and five failed server room attempts in 4 minutes at night, while ignoring a request-to-exit misfire that a simple alarm count would have flagged.

**Skills shown:** Physical security and access control operations, log analysis, rule design, Python, testing, CI.

All data is made up.
