# Walking Cities Parking

[![Check](https://github.com/walkingcities/parking-management/actions/workflows/check.yml/badge.svg)](https://github.com/walkingcities/parking-management/actions/workflows/check.yml) [![Apache License 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

**Self-hosted parking for HOAs, condos, apartments and their patrol partners.** A household can share a permit, an officer can check a plate on a phone, and a board can see where agents logged visits. A property controls its own records, even when its contractor changes. Download a private handoff ZIP with optional verified evidence photos.

**[Try the live parking demo](https://walkingcities.github.io/parking-management/)** · [Three-minute board and patrol walkthrough](demo/README.md) · [Set up online without a terminal](docs/hosting.md)

Use the demo on a phone with no account or installation. Register **GUEST7**, verify it in Patrol, and review the visit on the Board. A snapshot shares a separate two-hour practice copy. Use fictional data only.

**[Download the illustrated guide and cost calculator](https://github.com/walkingcities/parking-management/releases/download/v0.1.0/Parking-Guide.html)** · [Get the app](https://github.com/walkingcities/parking-management/releases/download/v0.1.0/Walking-Cities-Parking.zip) · [Pilot release notes and checksums](https://github.com/walkingcities/parking-management/releases/tag/v0.1.0)

![A fictional property with its permits, patrol checks, review queue and coverage](docs/screens/dashboard.png)

## Start here

| What you want | First step |
|---|---|
| See the experience and estimate costs before installing | Open the downloaded **Parking-Guide.html** in a browser for an offline tour, editable budget and printable launch checklist. The ZIP includes the same guide as **Start Here.html**. [Read the manager guide](docs/guide.md) online. |
| Run the actual demo locally | Download the [ZIP](https://github.com/walkingcities/parking-management/releases/download/v0.1.0/Walking-Cities-Parking.zip), unzip it and start Docker Desktop. Open **Start Parking.command** on Mac, **Start Parking.cmd** on Windows, or run `./start` on Linux. Select **Try a demo**. |
| Put an installation online | [Read the hosting guide](docs/hosting.md) first. The hosted option uses a paid service and persistent disk. |
| Prepare a pilot | [Manager’s launch checklist](docs/guide.md#before-launch) · [Pilot exercises](docs/pilot.md) · [Operations](docs/operations.md) · [Security](SECURITY.md) |

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/walkingcities/parking-management)

**Pilot release.** Use sample data first. Review approved local rules, permission boundaries and recovery procedures before live use. No app store, license fee, plate recognition provider, payment service or outgoing email service is needed.

## From a blank property to a first patrol

1. Pick a property template. Set the local time zone, maximum concurrent vehicles, guest duration, parking areas, patrol day and incident review policy.
2. Generate numbered units, paste household labels or upload a CSV. Preview skipped duplicates, fix any errors and confirm. Print the public QR sign separately from private access cards.
3. A resident scans the sign, enters a private code and registers, schedules, switches or ends a permit. A one-use guest invitation keeps the household code private.
4. An agent checks an exact plate and region, logs a visit or empty area, and can submit a documented incident. A search alone does not count as a check.
5. A manager reviews evidence, corrections and shift exceptions. A board viewer can download a coverage report without private details. Historical flags never dispatch a tow.

| Setup | Household | Patrol |
|---|---|---|
| ![Choose property type and contact](docs/screens/property.png) | ![View or switch a fictional permit](docs/screens/permit.png) | ![Confirm a permit on a phone](docs/screens/patrol.png) |

## Local install

Have [Docker Desktop](https://www.docker.com/products/docker-desktop/) or Docker Engine with Compose v2 running first. On a Mac or Windows PC use the matching **Start Parking** file above. Keep the startup window private. If a system policy blocks a launcher, review the source and follow the command-line instructions for your platform. Do not disable operating system protections.

On macOS or Linux, open a terminal in the unzipped folder and run

```sh
./start
```

Open [localhost:8000](http://localhost:8000). Keep the setup code in your private terminal. The sample community is isolated from real properties. On Windows PowerShell use `docker compose up -d --build --wait`, then `docker compose exec -T --user 10001 parking python manage.py show_setup`.

A local address works on that computer only. For phone access, use an HTTPS deployment and print fresh links. Stop with `docker compose stop`. The default Compose project `walkingcities-parking` keeps its `records` volume across downloads. **Keep that volume and an encrypted off-host backup.**

## Design and scope

Django 5.2, SQLite on one persistent disk, server-rendered pages, small local scripts and no tracking. One installation can manage multiple properties with independent rules and staff. It is designed for a trusted operator and modest traffic. The operator controls the entire database. Separate installations are appropriate for independent organizations.

The current release uses manual plate entry, online checks, manager-assisted recovery and shareable invitation links. It does not perform OCR, automated enforcement, automatic vendor synchronization, billing, email or SMS. Import households and [approved active and scheduled permits](docs/guide.md#moving-current-permits) from CSV. Historical incident migration still needs separate validation.

[Product brief](docs/product-brief.md) · [Contributing and tests](CONTRIBUTING.md) · [Apache-2.0](LICENSE)
