# Ownership and recovery

The property should control billing, the domain, hosting, storage and administrator recovery. Agree on who handles after-hours outages. The operator has technical access to every property on an installation. Staff access is narrower and can be revoked in the app.

## Copy one property for a handoff

Managers can open **Reports → Download a property archive**. Choose whether evidence photos belong in this copy. The ZIP is unencrypted and may contain sensitive identifiers, staff details and private notes. Store it on encrypted media and release only the parts needed by an authorized recipient. Use **Coverage CSV** for a board summary with no vehicle identifiers.

- The archive includes settings in `manifest.json`, areas, households, permits, checks, incidents, shift reviews and an activity log. Its manifest records file hashes and row counts. Optional processed photos match the incident IDs and stored SHA-256 checksums. If a photo fails verification, the download stops.
- Account credentials, household codes, invitations and sessions are excluded. Raw calendar data in the CSVs uses UTC. A leading apostrophe protects spreadsheet cells that could otherwise be interpreted as formulas.
- Use a quiet period for a large export. The server needs temporary space for the archive. If your host times out on a large photo collection, export without photographs and ask the operator to preserve the full installation backup. Keep the original installation available until the recipient verifies the handoff.
- The ZIP cannot reconstruct an installation. For a patrol change on the same service, offboard former staff in **Team**, cancel outstanding invitations and verify the new roles. Keep your historical records in place.

## Make a backup

On a Compose host, run `./backup` in the project folder. It creates an online SQLite snapshot, checks integrity, validates stored photo hashes, includes the installation key and verifies the archive. It makes no changes to the live database. The backup contains all properties, credentials and private evidence. The archive itself is **unencrypted**. Use an encrypted filesystem, restrict permissions and immediately keep an encrypted copy on independent storage. Do not upload it to GitHub, email or a chat.

For a host with shell access, run `python ops/snapshot.py export > /private/path/parking.tar.gz` under a private umask of 077. Verify with `python ops/snapshot.py verify < /private/path/parking.tar.gz`. Use a private location with space for the snapshot, transfer it over a secure channel, then follow the host's documented data handling procedures. Budget for temporary workspace roughly the size of the database. Monitor disk usage and cap evidence retention before reaching capacity.

Back up nightly, before changes, and whenever losing the interval since the last backup would be unacceptable. Test a restore regularly. A CSV download is useful for handoff and review. It cannot restore the application.

## Rehearse a restore

Use the same release that produced the archive and an unused Compose project name. Verify the destination has no running services or existing data. Replace the example path with your protected backup.

```sh
docker compose -p parking-recovery build
docker compose -p parking-recovery run --rm -T parking python ops/snapshot.py restore < /private/path/parking.tar.gz
PARKING_PORT=8181 docker compose -p parking-recovery up -d --wait
```

The tool refuses to replace existing data and verifies file hashes, database integrity and stored photos. Only restore archives from a trusted source. Checksums detect corruption. They cannot establish who made an archive.

Verify logins, household access, active and future permits, staff permissions, previous incidents and sample photos. Sessions and outstanding guest and staff links are excluded, so sign in again and reissue invitations. Keep the recovered instance off the public network until reviewed. Reconcile any records created after the backup. If the app asks for initial setup unexpectedly, stop and verify the volume. Keep the original installation intact until recovery is accepted.

## Update or roll back

1. Save a verified snapshot and the current release identifier. Read the release notes. Test the update against a restored copy.
2. On the same Compose project, fetch the chosen version and run `./start`. The entrypoint applies database migrations. Verify the health endpoint, staff account, current permits and a test plate.
3. If an update fails, keep the installation private. Restore the previous snapshot with its matching code into a new volume. Reconcile new activity before redirecting traffic. Never downgrade against a migrated database without checking compatibility.
4. The application clears expired sessions, demo records, links and throttles at startup. On long-running hosts, run `docker compose exec --user 10001 parking python manage.py tidy` regularly. Expiry is checked at access time. Cleanup does not delete historical property records.

## Account help

- A household code can be replaced by an authorized manager. Preserve the private cards before replacing another batch.
- An operator can reset a staff password with `docker compose exec --user 10001 parking python manage.py changepassword EMAIL` after verifying identity independently. This invalidates existing authenticated sessions on their next request. Two-step verification remains in place.
- If the authenticator was lost, the trusted installation operator can run `docker compose exec --user 10001 parking python manage.py recover_staff EMAIL` in a private terminal. Verify the person outside this system first. Confirm the exact address and set a different password using the hidden prompts. The command signs out existing devices and records the reset for the account’s properties. Sign in and enroll a fresh authenticator immediately. This operator-only reset covers all of that person’s properties.
- For vendor handoff, remove each departing member, cancel invitations, add named replacements and test their restricted views. Historical reports keep the recording account.
- If a secret or backup is lost or disclosed, restrict access immediately and involve the designated security contact. Do not casually replace app.key. Household hashes depend on it.
