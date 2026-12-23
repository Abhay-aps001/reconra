# Security and data boundaries

## Credentials

Secrets are read only at server-side integration boundaries. They are not stored in frontend code, browser snapshots, prompts, committed files, or ordinary CI. .env files are ignored; .env.example lists variable names only.

## Financial authority

The backend owns live reconciliation state. The frontend validates and presents public run results but does not calculate financial truth, mutate ledger values, or turn formatted currency into money values.

## AI boundary

AI is restricted to residual ambiguity and structured proposals. It has no authority to calculate fees, GST, taxes, settlement totals, or accounting values, and cannot directly mutate reconciliation state. Raw bank statements are not sent to the optional provider; residual evidence is sanitized before that boundary.

## Imports and storage

Supported imports are CSV, XLSX, and controlled text/table PDF. Scanned-PDF OCR is unsupported. Raw uploads are not retained in browser run history. Recent run snapshots are public, parsed RunResult data held in browser IndexedDB only, with a maximum of ten snapshots.

## Authentication and API access

The API uses one operator account configured with `AUTH_USERNAME` and
`AUTH_PASSWORD_HASH`. Generate the PBKDF2-SHA256 hash locally with
`python apps/api/hash_auth_password.py`; never put the password itself in frontend
configuration. Missing authentication configuration fails closed: protected API
routes return `401`, and login reports a server configuration error.

Authenticated sessions use random, opaque `HttpOnly`, `SameSite=Lax` cookies with
an eight-hour lifetime. Cookies are marked `Secure` outside development, local,
and test environments; production deployments must use HTTPS. Logout revokes the
server-side session. Every API write requires a CSRF token, including login and
logout. The health endpoint remains public. Run results and artifacts, as well as
all import, reconciliation, Razorpay, and exception operations, require a valid
session.

Sessions and live reconciliation runs are held in process memory. This matches
the repository's current transient API state, but deployments with multiple API
workers or instances must provide a shared session store and shared run state
before scaling out. Browser IndexedDB snapshots remain local to the browser; they
are not served to unauthenticated API requests.

## Razorpay

Razorpay is Test Mode only and read-only. There are no production controls or payment, capture, refund, payout, or settlement mutation endpoints in the product.

## Limitations

Reconra has no multi-user account management or durable server database in this
repository state. The API session and run stores are transient. A saved benchmark
result is explicitly non-live evidence and never a current reconciliation result.
