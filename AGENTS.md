# Working on Walking Cities Parking

The [product brief](docs/product-brief.md) is the standing goal. Use it to prioritize new work. Follow the user's current scope and preserve their changes.

## Who the product serves

Design for a first-time volunteer manager, a household sharing limited permissions, a guest with a phone, a patrol agent on a night shift and a board replacing a contractor. Keep core workflows usable without a paid API. A second property must be configurable without editing the code.

## How to verify a change

- Follow [the test guide](CONTRIBUTING.md) and the relevant [pilot exercises](docs/pilot.md). Use synthetic records. Exercise the updated workflow through the actual interface, including a failure and recovery when possible.
- Keep access property-specific. Recheck authorization and current permit rules on writes. Keep observation, permission, physical warning delivery, escalation and human decisions distinct.
- Keep local setup and deployment instructions current. If a schema changes, test a populated upgrade and a separate restore. Treat the ZIP export and full backup as different tools.
- Keep public files free of property records, access codes, invitations, private research, local paths and screenshots of live installations. Review the contents of each release.
- Report evidence and open risks. Separate automated tests from field acceptance, estimated costs from actual bills and a pilot from an authorized switch.
