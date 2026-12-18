# Choose where your parking records live

Use an account the community controls, with two trusted people able to recover it. Do not put actual household lists, evidence, keys or exports in a public repository.

## Try the setup first

Open the [practice demo](https://walkingcities.github.io/parking-management/) on any recent phone or computer. Choose **Set up**, select a property type, adjust sample rules, and review. Expand **Ready to set up the full app?** and click **Save settings** to keep a small file called `parking-settings.json`. Leave that file as downloaded. Starting a demo creates no hosting account and issues no real permits.

## Guided hosting on Render

This route uses a browser throughout. You will need the community’s hosting account, a password manager, a public help contact and the approved parking rules. The manager can enter homes directly or upload a CSV. Hosting and backups still need an owner.

[Open the deployment form](https://render.com/deploy?repo=https://github.com/walkingcities/parking-management) to review the blueprint before buying anything. This path requires a Render account and paid resources. The [blueprint](../render.yaml) requests one 512 MB web service and a 5 GB [persistent disk](https://render.com/docs/disks). At the [published rates](https://render.com/pricing) checked in December 2026, the example is $7 plus $1.25 for disk, or **about $8.25/month ($99/year)** before any workspace charges, traffic, domain, independent backups, support or taxes. Check the actual plan and price in your account. The free web tier lacks the required persistent disk.

1. Sign in on the hosting provider. Choose a region and workspace allowed by your property’s data policy. Check the price and disk before approving.
2. When prompted for **SETUP_CODE**, generate a long, unique random value in your password manager (at least 24 characters recommended). Save it there. This unlocks the first manager account. Never share it with residents.
3. After deployment, open the HTTPS address from the hosting dashboard. Click **Set up a property** and enter your code. Create a manager account using a different password. Subsequent visitors cannot claim the installation.
4. On the first property screen, optionally open **Use demo settings**, choose the saved file and click **Load settings** before typing. Available on the current main branch, after the v0.1.0 ZIP. This replaces an unfinished draft. Check the proposed areas and guest invitation limit. Set the maximum for regular permits separately. Replace the sample home labels with your own or clear them before uploading a CSV. No practice activity transfers.
5. Confirm the property’s time zone and contact. Follow the [manager guide](guide.md). Test on a phone before printing. If you add a custom domain, point **PUBLIC_URL** to the new HTTPS origin, redeploy and reprint the signs. The default uses Render’s [external URL](https://render.com/docs/environment-variables).
6. Choose **Two-step sign-in** from the account menu and invite a backup manager. Keep operator recovery separate. Test backup and restore before processing live data.

New upstream commits do not automatically deploy. Review changes, back up, and deploy an approved revision. Keep a single instance. The disk must stay mounted at `/var/lib/parking` through restarts and releases. Stop if a previously configured service offers to create the first manager again. Reconnect the original disk first.

The configuration has been checked against Render’s [published schema](https://render.com/schema/render.yaml.json). A paid deployment and provider-specific billing have not been tested.

## Run it yourself

Use a supported Docker installation with Compose v2. Download and unzip the source or clone the project. Open **Start Parking.command** on Mac or **Start Parking.cmd** on Windows. On Linux or in a macOS terminal, run `./start` privately. It starts one container on loopback and displays the initial setup code only before the first manager exists. This launches the same Compose project named `walkingcities-parking` each time, even after downloading a newer release. For an independent test installation set a different `COMPOSE_PROJECT_NAME` and an unused port. To select another local port, run `PARKING_PORT=8181 ./start`.

For production, configure an HTTPS reverse proxy on the same host, then set `PUBLIC_URL=https://parking.example.org` in a local, private `.env` file. Replace the example with your real domain. Preserve the host, strip untrusted forwarding headers, set X-Forwarded-Proto to https, cap uploads at 10 MB and keep the backend reachable only through your proxy. Set access logs to omit sensitive paths, query strings, credentials and request bodies. Forward only the intended domain. Use a persistent, encrypted local disk. Use HTTPS before sharing links.

| Setting | Default and purpose |
|---|---|
| PUBLIC_URL | External HTTPS origin with no path. Defaults to Render's supplied external origin or local-only access. |
| DATA_DIR | In the image, /var/lib/parking. Includes the private application key, initial setup code if generated locally, and database including photos. Protect this directory as a unit. |
| SETUP_CODE | Private initial claim code. Local Docker generates one on first boot. Render prompts for it. |
| ALLOW_DEMO | Local demo enabled by default. Public hosting defaults off. Keep it off on the internet. |
| DEBUG | Off. Do not enable on a public host. |
| PARKING_PORT | Local host port for Compose. Defaults to 8000. |

A separate public URL per organization keeps independent owners apart. Multiple properties can share a trusted operator on one installation. Do not scale this version to multiple application instances or place SQLite on shared network storage.
