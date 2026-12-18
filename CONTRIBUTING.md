# Contributing

Use synthetic data and a separate local data directory. Do not submit real property records or private links. Use a recent Python 3.13 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync --locked
uv run python manage.py migrate
uv run python manage.py show_setup
uv run python manage.py runserver
```

Open http://localhost:8000. Before submitting a change, run the same checks as CI.

```sh
uv run ruff check
uv run ruff format --check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py collectstatic --noinput
uv run python manage.py test
uv run python tests/roundtrip.py
uv run playwright install chromium
npm ci --prefix tests --ignore-scripts --no-audit --no-fund
export AXE_SCRIPT=tests/node_modules/axe-core/axe.min.js
uv run python tests/browser.py
uv run python tests/tour.py
docker compose up -d --wait --build
uv run python tests/deployment.py
```

If Chrome is already installed, use `CHROME_CHANNEL=chrome uv run python tests/browser.py`. The browser suite launches a disposable loopback server and creates a fresh database. Set TEST_ARTIFACTS to an existing private scratch directory to capture synthetic print previews and UI screenshots. Do not publish cards, codes or invitation URLs.

The deployment test starts a separate container with no external network and temporary storage. It simulates a trusted proxy, verifies HTTPS handling, and confirms the first login with fictional data. It does not contact a hosting provider.

Node is needed only to install the pinned axe-core accessibility test library. Without AXE_SCRIPT the browser tests still exercise the workflows. Automated checks do not replace testing with people who use assistive technology.

## Prepare a pilot release

1. Use a clean checkout. Check the public examples for invented data only. Verify the workflow on the intended commit and confirm the intended license. Run a fresh installation and a backup restore with disposable records.
2. Review the seven images named in [the guide builder](ops/build_tour.py). Do not use screenshots captured at a real site. Build the self-contained guide with `python ops/build_tour.py /tmp/Parking-Guide.html`. Open it offline and test print layout and calculations.
3. From the reviewed commit, create a versioned source ZIP with `git archive --format=zip --prefix=walkingcities-parking/ --output=/tmp/Walking-Cities-Parking.zip HEAD`. Unpack in a temporary location, inspect the contents, test the launcher with a different Compose project and port, and generate SHA-256 checksums for the exact downloads.
4. Publish the reviewed files on the corresponding GitHub pre-release. Include known limitations and verification status. Check the public downloads and hashes. Keep any site-specific worksheets outside the repository and release.

Regenerate the deployment lock after dependency changes using `uv lock` and `uv export --no-dev --no-emit-project --no-header --output-file requirements.txt`. Run a clean Docker build. Include tests for rejected requests, property isolation, double submissions and role changes when modifying access or data rules.

- [Product brief](docs/product-brief.md)
- [Data model](parking/models.py) and [parking rules](parking/services.py)
- [Authorization](parking/access.py) and [routes](parking/urls.py)
- [Reporting](parking/management_views.py) and [recovery](ops/snapshot.py)

By contributing, you agree that your contributions are licensed under the project's Apache License 2.0.
