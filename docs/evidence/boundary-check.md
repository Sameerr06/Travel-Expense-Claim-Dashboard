# Boundary Check

The workflow suite verifies both the HTTP response and persisted state/history:

- Valid decisions update the claim once and append one history row.
- Wrong role returns 403 without changes.
- Repeated decisions return 409 without a second history row.
- Missing reject comments return 400 without changes.
- Missing receipts and policy-limit failures return 409 without changes.
- Competing review requests allow only the first decision to succeed.
