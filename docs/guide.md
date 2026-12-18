# Manager’s guide

## Take a tour

[Start the local app](../README.md#local-install) and choose **Try a demo** before creating an account. It opens Willow Court, a private two-hour example. Do not use real resident data in the demo. Exit from the banner when finished.

![First run with setup and demo buttons](screens/start.png)

1. In **Patrol**, look up **SAMPLE2** in **CA**. You should see a valid permit. Choose an area and log a check. Search alone leaves the visit count unchanged.
2. Look up **DEMO42** in **CA** to see prior incidents. In **Incidents**, open a report, review it, and practice entering a correction. No messages or towing requests are dispatched.
3. Open **Launch kit → Preview private cards**. Use Home 101’s code in the resident view in the same browser. Register an invented plate, then switch vehicles. Old coverage ends only when the replacement succeeds.
4. Open **Reports**. A shift can cross midnight. Compare vehicle checks, distinct vehicles and empty areas. A visit says an agent logged something there. A missing record means coverage is unknown.

## Gather these items

- The approved parking rules and any exceptions by area. Ask your board which incidents count and who reviews them.
- A list of unit labels, such as Home 101 or Suite B. Choose labels that stay useful when residents move out. Leave private resident details out.
- A support contact safe to print publicly. Designate a second trusted manager and someone to own hosting and recovery.

## Set up

The installer creates the first account using a private code. This operator can add properties via the account menu → **My properties**. Invited managers control only their assigned property.

1. Choose the nearest template. Confirm the time zone and typical plate region. If you have a parking map approved for public use, add its HTTPS link. It appears with the rules on the resident and patrol pages. The templates suggest editable limits. Your approved rules take precedence.
2. Set vehicle capacity, stay lengths, the review threshold and the start of the patrol day. Each area goes on its own line. Use `Visitor row, 24` for a 24-hour restriction. A permit does not measure how long a vehicle stayed in one place.
3. For numbered units, open **Build a list**, enter a range for each building or floor and edit any exceptions. You can also paste one home per line or use [this CSV](households.csv). A CSV with several columns needs a unique header. If the app cannot identify the right column, type its exact heading. It imports only that column. Review duplicates before confirming. A retry skips existing labels. A changed label is treated as a new home.
4. Check the preview. **Create property** makes the resident page available. No invitations are sent. Save the private cards immediately, in a protected place. Codes stay visible to the creator for up to 30 minutes, until cleared, sign-out or the next batch. Give a home only its own card.
5. Check the sign with a phone on mobile data. Every card and sign links to the property page. If you see a local-address warning, finish [hosting](hosting.md) before distributing anything.

## Moving current permits

**Households → Bring over permits** lets you keep approved active and upcoming registrations without requiring residents to start again. Make a backup first. Review the import with the operator responsible for the source data. Obtain an authorized file and keep it private. Use the generated sample for the current time zone and a template. Do not import a sample vehicle into a live installation.

1. Add households first. Match the unit labels to your source. Only capitalization and repeated spaces are ignored. Keep leading zeroes, especially when using a spreadsheet.
2. Copy **only approved active and scheduled** registrations into a UTF-8 CSV. Remove canceled, declined, unconfirmed or disputed rows and all contact details. Include the five headings below. The importer accepts common alternatives such as `License Plate`, `State` and `Valid Until`. It also recognizes this app’s permit export. Use at most 2,500 rows and 1 MB per file.
3. Use year-month-day and 24-hour times with minutes in the property’s time zone, or include explicit UTC offsets. Use offsets at daylight-saving transitions. Check the start and end dates, maximum duration, household access, region and any overlaps. If the approved policy has changed, reconcile existing exceptions separately.
4. Preview before confirming. Compare new and skipped counts with the source. Previously recorded intervals, including canceled ones, stay unchanged. A nonempty `ended` field or an end time in the past excludes the row. If included, a `status` field must indicate active, approved, scheduled, upcoming or valid. Other columns are ignored. Never rely on an unrecognized revocation column to exclude a vehicle.
5. Confirm within 15 minutes. The app rechecks the entire proposed batch, so a conflicting live booking or change of occupancy can stop the import. If rejected, review the row messages and upload the corrected file. Nothing in that batch is added on failure. Reconcile accepted permits in **Reports → Permit history** and spot-check through Patrol. End a mistakenly imported permit through Households. The original record remains auditable.

```csv
unit,plate,region,start,end
Home 101,EXAMPLE1,CA,2030-01-15 09:00,2030-01-15 17:00
```

The dates illustrate the format. Use actual approved dates. Do not convert historical citations, photos or warnings to permits. Preserve them separately under the property’s retention policy and review the prior history manually before any adverse decision.

## Before launch

- [ ] The organization controls the host, domain, backups, recovery records and staff roster.
- [ ] Two managers can log in independently with two-step sign-in. An officer can check a plate without seeing addresses or exporting records.
- [ ] Scan a sign and register a test vehicle. Confirm the plate, region and local time on a second device. Try a conflict and a switch. End the test permit.
- [ ] Test guest access in a separate browser. A guest link expires after 24 hours by default, configurable from four hours to seven days, and allows one registration. Stay duration is a separate limit. Occupied household capacity still applies.
- [ ] Confirm the limits with the authorized property team, including rules for deliveries, accommodations, fire access and special areas. Agree on contract coverage and who handles exceptions.
- [ ] Test a backup restore. Agree on a retention period for checks, photos, incidents and exports. Set a review date for that policy.
- [ ] If replacing an incumbent, compare against it read-only first. Reconcile all active and future permissions and prior incidents before switching. Use one authoritative source at a time. Keep the old process available for rollback.

## Review a patrol invoice

In **Settings**, select expected weekdays based on when a shift starts. For a Monday night shift that runs past midnight, choose Monday. Open **Reports**, select 7, 14 or 28 patrol days, and set the last day of the period. Print or download **Coverage CSV** for the board.

- A search alone adds nothing. One logged vehicle observation, with or without an incident, counts once. The same plate and issuing region seen again that shift is a repeat. An empty visit adds activity in that area without adding a vehicle.
- The summary compares completed shifts to the current schedule and active area list. It excludes the shift still in progress. Check changes in hours, time zones, agreements and area boundaries separately. An area without a record is unknown. One entry does not establish a complete patrol.
- Managers choose **Review day** to request follow-up, document an approved exception or record a completed review. Each note stays in manager history. Board viewers see the latest status and aggregate numbers only. A review leaves observations untouched.
- Agree on expected zones and frequency with the contractor. Check incomplete days against the signed agreement and the contractor’s records before acting. The current report groups one patrol day at a time. It does not certify how many rounds were completed or how long the agent stayed.

## Day-to-day help

**All permits in use.** Choose **Switch vehicle** to replace an active permit now. Choose **Schedule another vehicle** to keep current coverage. The app offers the next continuous household opening for the displayed length of stay, including any future reservations. Confirm the exact start on the form. If availability changes before confirmation, review the new time and try again.

**No smartphone.** A manager verifies the caller and chooses **Households → Register on behalf of home**. Share the exact start and end time with the caller.

**Expiry reminder.** Residents and guests can add an event to their calendar using **Add an expiry reminder**. Open the file, verify the end time and check how your calendar handles alerts. The file requests a 15-minute alert and contains no plate, address, property name or code. Delete an old reminder if you switch or cancel. The app does not send an email or text.

**Lost code.** After verifying identity, use **Replace code**. This revokes active household sessions and invitations. Current permits continue. **Pause access** blocks new activity. **Process move-out** ends current and scheduled permits too.

**New patrol company.** Create a separate Patrol agent invitation per person in **Team**. Deliver each private link securely to the verified recipient. Remove departing members and revoke pending invitations. Preserve old checks and case records. Give board members the aggregate-only Board viewer role.

**Mistaken incident.** A manager can void it with a reason. It stays in the audit trail and is excluded from future counts. Review older flags on their merits. Confirm the physical warning history, vehicle identity, current rules and evidence before considering any action. A system flag is a request for human review.

**Outage.** Pause adverse actions. Follow your approved manual process, record exceptions privately, then verify the live permit state after recovery. Do not assume an unavailable result means a vehicle lacks a permit.
