# Security

Secrets handling (OD-P1-KEYSTORE-01, Owner decision 2026-11-28):

- The provider API key is stored in a local key file (`provider.key`,
  mode 0600) under the runtime root. It never enters argv, env, logs,
  the Vault, backups, exports, or any API response. This supersedes
  the earlier LOCAL-P0-B §5.4 macOS-Keychain-only storage; the
  Keychain remains in use only for the init-time availability probe
  and best-effort cleanup of legacy entries.
- The Vault is created 0700 with 0600 metadata files (B-14 baseline;
  verified by `doctor`).

Report vulnerabilities privately to the Owner. Do not include real credentials,
Vault paths, user content, or production data in issues or evidence.

`make scan-secrets` is a local guardrail, not a substitute for review.
