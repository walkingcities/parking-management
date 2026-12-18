# Security and privacy

Use private vulnerability reporting on GitHub if enabled, or contact an organization maintainer privately. Do not put vulnerabilities, credentials, access codes, addresses, staff details, plates, photos, backups, session links or production logs in public issues.

- Start with synthetic data and review local data-handling obligations. Use an HTTPS origin, encrypted disks, private backups and named accounts with authenticator verification. Staff invitations are private bearer links for new accounts. Verify the recipient and delivery method. There is no email ownership check.
- Managers can view records, evidence, exports and permissions for their property. Patrol can view plate status and limited history and record visits. Board viewers receive aggregate reports. The hosting operator and anyone able to read the volume can access the entire installation.
- Household codes are high-entropy random values. The household record stores a keyed digest. Newly issued codes can be printed from the creator's server-side session for up to 30 minutes. Clear the print batch promptly. Treat session storage, authenticator secrets, links and logs as sensitive.
- Guest links are one-use secrets. Keep them out of public chats, screenshots and proxy logs. Photos are decoded, resized and saved as JPEG with new metadata. No system can remove identifying information from the visible subject automatically.
- Application rate limits supplement host-level protection. Configure edge limits and upload caps. A shared reverse proxy can cause several visitors to share a rate limit. Review before a large rollout.
- This pilot has no automatic historical record deletion. Establish a retention, redaction and legal hold procedure before collecting real data. Review evidence and exceptions manually. No system determination is legal authority to tow or impose a penalty.

See [hosting](docs/hosting.md) and [recovery](docs/operations.md). An automated dependency check and application tests do not replace an independent deployment review.
