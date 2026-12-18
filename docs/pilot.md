# Pilot acceptance guide

The goal is a first-time manager completing setup in 15 minutes of active work with a prepared roster. Human setup time has not yet been measured. Keep the existing system authoritative during evaluation. Use fictional identifiers in the pilot until your property has approved the handling of live records.

## Run a short rehearsal

Start from a fresh installation. Recruit a manager unfamiliar with the software and a patrol representative. Use the [manager guide](guide.md) for help only if needed. Note when and why someone needed help. Record active time, waiting for downloads or hosting, printer time and outside help separately.

| Task | Expected result |
|---|---|
| Try the demo and find a valid vehicle | SAMPLE2 and CA shows a permit. A lookup adds no patrol activity. |
| Create a property and roster | The manager selects a template, confirms local restrictions, previews duplicates and corrects an invalid row. The review matches the prepared roster. |
| Make and check the launch kit | One sign works for every household. Each card shows only its own code. The code is absent from the QR payload. |
| Register a vehicle | A second person enters a private code and registers in the local time zone. A patrol agent sees the correct status on a different device. Stop the setup timer here. |
| Handle an overlap | Two simultaneous submissions for a single opening leave one active permit. A rejected switch preserves the old permit. A later booking starts no earlier than the opening. |
| Handle a visitor | Send a fictional invitation privately within the test group. A separate browser can use the link once and cannot see other household activity. Revoke an unused invitation. |
| Test the night route | With the service private, use ten fictional checks with known results. Aim for ten checks in five minutes with no incorrect decisions. Include a valid permit in a restricted area and a loss of connectivity. Pause decisions if status cannot be verified. |
| Correct a warning | A manager can void a test case with a reason. It stays in the history and drops out of future counts. A historic match alone cannot order a tow. |
| Reconcile patrol work | Compare the report with a prepared log that crosses midnight. Test empty areas, repeat visits, missing entries and an approved exception. Board viewers can download coverage without plates or notes. |
| Hand off to a new contractor | Revoke an active agent and confirm that access stops. Verify the original checks remain. Confirm that a different property is unaffected. |
| Prove recovery | A second operator restores to a new volume and verifies household access, an active permit, evidence and the administrator login. Reissue outstanding invitations. |

## Keep a private decision record

Record the software version, devices, test date, role, task, elapsed time, errors, help needed and decision for each exercise. Keep screenshots and real identifiers out of public issues. Postpone adoption if authorization, access boundaries, prior warning records, backups or the fallback procedure are unresolved.

Before a full cutover, obtain the actual renewal and patrol quotes. Agree on support coverage and complete a separately authorized comparison against the current provider. Reconcile current and scheduled permits completely and check four weeks of patrol records against the agreed schedule. Test signs from the street on mobile data. Keep a documented reversal path and a named decision maker.

## What the automated checks cover

[CI](https://github.com/walkingcities/parking-management/actions/workflows/check.yml) exercises a new installation, two differently configured properties, browser workflows at four widths, selected accessibility rules, concurrent reservations, data exports, a backup restore and an isolated container behind simulated proxy headers. The [test instructions](../CONTRIBUTING.md) explain how to repeat these checks.

A field trial, testing with assistive technology, a production hosting review, live vendor integration and a legal or security review are separate work. The current version supports online, manual plate entry, individual physical warnings, optional photo capture, CSV migration of authorized permits and human review. It does not import historical enforcement cases into escalation counts, send email or text alerts, collect fees, recognize plates or authorize towing.
