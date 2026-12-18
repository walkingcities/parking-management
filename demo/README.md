# Walking Cities Parking practice demo

[Try the interactive demo](https://walkingcities.github.io/parking-management/) · [Set up the full app](../docs/hosting.md)

## A three-minute board and patrol walkthrough

1. Open the main link. Select **Set up**, choose a property type and home count, then check the vehicle limit, guest hours and parking areas. Keep the sample values or adjust them. Select **Start my demo**.
2. In **Resident**, register **GUEST7**. Try **Invite someone to check a plate** and **Copy snapshot link**. Send that link to the patrol tester or use **Try this in Patrol** yourself.
3. In **Patrol**, select **North row** if using the default areas. Look up **GUEST7** and log the check. Try **BAY204** for a missing permit and record a practice case. No real notice is sent.
4. Open **Board** on the device that logged the check. Confirm the area visit and incident, then try **Mark reviewed**. A recorded visit does not establish that every vehicle was checked.
5. To hand back the results, send another snapshot. Ask which steps would slow down a nighttime patrol and which reports the board would use to verify service.

**Share the main link for independent trials.** Everyone starts with fresh fictional data. A snapshot includes settings and practice actions in the URL fragment. Anyone with the link can read them. Each recipient gets a separate copy with the original two-hour window. Later edits do not sync. The expiry is for rehearsal convenience, not a privacy boundary. Use only the sample choices. The trial accepts no uploads, free-text plates or personal details.

**Keep the rules.** Choose **Set up** and review the settings, then select **Save settings** under **Ready to set up the full app?**. Keep the JSON file as downloaded. The full app on the current main branch can load it during property setup. It carries property type, home count, vehicle limit, guest invitation limit and area names. There is no transfer of permits, incidents, users or access codes.

## Developer notes

This directory is a separate client for demonstrations. The actual service is the Django project one level up. The two apps share a settings format. The public demo has no sign-in, role separation or live enforcement capabilities. It uses the device clock.

With Node 24, run these commands from this directory.

```sh
npm ci --ignore-scripts
npm test
npm run build
python3 -m http.server --directory dist --bind 127.0.0.1 5176
```

Open http://127.0.0.1:5176/. Publish only the reviewed files from `dist/` to the root of the Pages branch. Include the license notices. The static build selects `app/snapshot.ts`, disables network connections with a content security policy, and rebuilds each copy from validated sample actions. A separate server-backed variant uses the same views in a Vinext Worker with the snapshot build flag unset. Its D1 schema and migration live under `db/` and the route under `app/api/demo/`. That variant is for shared rehearsals, requires a DB binding and host configuration, and is outside the Pages build. Session IDs grant access to all practice views until expiry. Expired rows are cleaned in batches on new session creation.
