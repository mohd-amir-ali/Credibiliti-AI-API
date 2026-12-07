# Publish source and run the API

## Existing Git checkout

Version 3.0.0 runs from the repository root. FastAPI serves the interface from `web/`. The Docker build includes the API, its runtime requirements and that interface.

To review the integration in GitHub Desktop, choose Add Local Repository and select this checkout. The included GitHub Actions workflow runs on a push or pull request and also supports manual runs.

Description: `Explainable loan eligibility API with transparent policy checks, realistic what-if scenarios and a privacy-conscious web interface.`

Topics: `explainable-ai`, `xai`, `fintech`, `fastapi`, `python`, `loan-eligibility`, `counterfactual-explanations`, `responsible-ai`.

Keep the repository private while reviewing if that suits your client arrangement. The package does not prescribe a license or change ownership.

## Host the application

Use a backend host that supports a Python web service or Docker. Configure an HTTPS public endpoint and connect it to your GitHub repository. Hosting plan availability, limits and charges must be checked before provisioning; no paid resource has been created by this package.

For a Python service:

- Runtime: Python 3.12 or 3.13.
- Build: `pip install --require-hashes -r requirements.txt`.
- Start: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-proxy-headers --no-access-log`.
- Health path: `/health`.
- Set `APP_ENV=production`.
- For private integration, set `CREDIBILITI_API_KEY` to a cryptographically random value of at least 32 characters in the provider's secret settings.
- For a deliberately public, fictional-data demonstration, set `ALLOW_PUBLIC_DEMO=true` and omit the key. This allows anyone to call the API within the basic limits.

The `.env.example` file is documentation. The app does not automatically load a `.env` file; use real environment variables or your hosting provider's secret settings.

## Persistent private storage

Set `CREDIBILITI_DATA_DIR` to a dedicated private directory on a persistent disk owned by the service user. On macOS its default is `~/Library/Application Support/Credibiliti-AI-API/`. Linux uses the user's XDG data directory and Windows uses LocalAppData. The local launcher generates `local.key` with owner-only permissions on first use when no external key is configured.

Production requires `CREDIBILITI_STORAGE_KEY`, a URL-safe base64 Fernet key generated once with `python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'` inside the project environment. Put it in the host secret manager. Set `CREDIBILITI_ORIGIN` to the exact external HTTPS origin when terminating TLS at a reverse proxy. Production cookies use the Secure flag. Preserve the same key when migrating local records to a host. A mismatched key stops startup.

Back up SQLite consistently with the SQLite backup API or while the service is stopped. Secure the key backup independently and test restoring both. Loss of the key prevents recovery of encrypted records. Protect development backups containing the local key as credentials. Account recovery and automated key rotation are outside this release.

For Docker, build `docker build -t credibiliti-ai-api .`. Mount durable storage at `/var/lib/credibiliti` writable by UID 10001, supply the origin and storage key through host configuration, and put an HTTPS reverse proxy in front. A single instance on a local durable filesystem fits the current SQLite implementation. Set account admission and infrastructure storage quotas before opening registration broadly.

## Website integration

The included website is served by the same API host at `/`, avoiding cross-origin configuration. API docs are at `/docs`. The OpenAPI contract is at `/openapi.json`.

To connect the separate original website later, replace its browser-side eligibility calculations with these endpoints. For a different frontend origin, configure `CORS_ORIGINS` with exact comma-separated HTTPS origins. CORS is a browser permission mechanism, not authorization. A private integration must keep its key on a trusted server; do not embed it in a GitHub Pages site.

## Acceptance before sharing

- Run an assessment with the example inputs and verify the payment-burden explanation.
- Compare term and amount changes; check both EMI and total interest.
- Add a late payment and confirm scenarios do not erase it.
- Test zero term, an out-of-range score and an unknown request field through `/docs`.
- Test the intended API-key or public-demo mode.
- Check phone and tablet layouts, keyboard use and Print to PDF.
- Set up distributed limiting and operational monitoring before scaling beyond a controlled demonstration.

After deployment, replace future demo links with the actual verified URL. No live-demo badge or production endpoint is fabricated in this package.


## v3 release checks and rollback

On a staging origin, request the product catalogue and run all five examples through review and completion. Check that review omits loan status, missing inputs receive HTTP 422, session cookies require HTTPS and a stored report reopens after restarting the service.

Before rollout, take a consistent SQLite backup using the SQLite backup API, and back up the matching storage key separately. Rehearse recovery in a separate directory. If rolling back to v2, stop writes and restore the previous service and a matching pre-upgrade database snapshot together. The older application cannot interpret newly created v3 reports. Retain the v3 database separately to reconcile records created since the backup.
