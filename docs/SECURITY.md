# Security and privacy boundaries

## Accounts and sessions

The service stores lowercase usernames, random salts and scrypt password digests (N=131072, r=8, p=1). Sign-in uses a constant-time digest check, a generic credential error and bounded concurrent password work. Registration and login share a ten-request-per-minute limit per direct peer, in one worker. Login rotates the current opaque session token. The database holds its SHA-256 digest and absolute eight-hour expiry. Logout revokes the current session. Cookies are HttpOnly, SameSite=Strict and restricted to /v2. Production enables Secure.

Private mutations require the workspace request header. Browser requests with an Origin must match the application's own origin, using CREDIBILITI_ORIGIN behind an HTTPS proxy. Cross-site browser mutations are rejected. All collections, reads and deletes scope database queries to the session owner. The optional deployment API key applies alongside session authentication. Client sessions can access their own saved assessments and PDFs. A self-registered bank reviewer session can record progress on the three fictional cases. Bank registration does not verify employment or institutional identity. Email verification, password recovery, MFA and sharing real client records are outside this release.

## Private records

The application encrypts assessment JSON, PDF contents and document filenames with Fernet authenticated encryption before SQLite persistence. Record IDs, sizes, timestamps, owner relationships and usernames are database metadata. The application process can decrypt private records. The local development key resides alongside the database in a private directory. Access to both allows decryption. Production requires a separately supplied secret. Only the web assets directory is mounted over HTTP.

PDF uploads require a signed-in owner, an allowed filename, a PDF signature and an end marker. The maximum is 2 MiB per file, ten PDFs and 100 saved assessments per account. Quota checks and writes share one database transaction. Downloads use attachment disposition, nosniff and an opaque content type. The application does not execute PDFs, parse evidence, scan for malware or verify document authenticity. Downloads should be opened with a maintained PDF viewer. Record deletion removes the live row. Backup retention and secure disk disposal depend on the host.

Guest calculations and historical model queries are transient. The model reads bundled parameters at startup; private files and account activity do not train it. The browser uses memory for drafts and the developer API key. User-requested downloads are local files.

## Operations

Normal JSON bodies are capped at 16 KiB. The document endpoint has a separate bounded envelope for base64 transport. The API applies per-process request limiting, no-store response headers and origin restrictions. The launcher disables access logs and forwarded-header trust. Configure HTTPS, restricted backups, host quotas, trusted ingress and log redaction before a hosted rollout. The default public-demo flag enables access and registration when an integration key is absent. Application tests do not establish production capacity, regulatory compliance or resistance to every threat. See [deployment](DEPLOYMENT.md) and [validation](VALIDATION.md).
