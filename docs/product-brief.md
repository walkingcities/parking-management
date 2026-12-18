# Walking Cities Parking · Build brief

## The goal

Build and publish **walkingcities/parking-management** as independent, open-source parking software that a volunteer board member, property manager, or patrol contractor can confidently use. An HOA, condominium, apartment community, or other residential property should be able to adopt it without commissioning custom software. Optimize for the first-time manager and the person standing outside at night with a phone.

A new manager should be able to start from a clean deployment, try a fictional property, configure a real one, print the welcome kit and complete a test registration and patrol lookup in **15 minutes of active setup** with a prepared roster. Treat this as a target to test. Report machine timings and actual usability studies separately.

## What white-glove means

- Offer a guided hosting path and a one-command self-hosted path. Explain costs, ownership, backups, upgrades and recovery up front. No vendor account or third-party API should be required for the core workflows.
- Start with a welcoming preview and sensible templates. Ask plain-language questions about households, vehicles, guest pass lengths, local time, special zones, warnings and contact information. Let managers preview the resulting rules and change them later. Never hardcode any property's policy, address or branding.
- Accept pasted units and an ordinary CSV. Map fields, explain row errors and duplicates, preview before writing and make a retry safe. Generate private household credentials, scannable signs, handouts and a test checklist. Guide the manager through launch, including a person who needs phone assistance.
- Let people register, replace or end a permit from a phone without an app download. Explain conflicts and provide private expiring guest invitations. Make it possible to rotate access when a household changes.
- Give named patrol agents a fast, privacy-limited plate lookup. Distinguish permit state from parking conduct and historical escalation. Record physical checks, evidence, warnings, corrections and supervisor decisions. Require human decisions for adverse action. Never dispatch a tow automatically.
- Give managers a clear picture of coverage, exceptions and decisions by date, shift and area. Support changing patrol vendors without losing history. Provide data export and a tested way to restore the whole installation.
- Use an accessible, polished mobile and desktop experience with useful empty, error, offline and recovery states. Publish a maintainable, documented codebase, CI and reproducible release instructions. Include only original code and appropriately licensed dependencies and assets. Use synthetic examples exclusively.

## Working method and definition of done

Build working vertical slices, starting with setup, registration and the patrol result. Run each through the real interface, repair defects and repeat. Test at least two materially different property configurations on clean state, including simultaneous bookings, expiring invites, role boundaries, multi-property isolation, revoked access, corrected warnings, failed imports and a backup restore. Document what was exercised, residual limitations and costs. Recheck a fresh clone and the public repository before claiming completion. Keep feature and release claims tied to reproducible evidence.

Maintain the full objective through interruptions. Preserve the owner's work. Work around local failures where possible. Ask before spending money, sending external communications or using real personal records. Keep public releases free of any private planning files, credentials, addresses, vehicle identifiers, resident contact information or live service data.
