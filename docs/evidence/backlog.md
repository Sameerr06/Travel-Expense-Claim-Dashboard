# First release backlog

The work is ordered so that each item only depends on things above it. Every item points to a screen, a rule or one of the acceptance cases, so nothing here is "just in case" work.

| Order | Feature or task | Depends on | Proof it works |
| --- | --- | --- | --- |
| 1 | Claim data model and input validation (category, amount, date, description, receipt) | Nothing | Malformed input case: an amount of "abc" returns 400 and no claim is created |
| 2 | Create form and claim list (Create and List screens) | 1 | Requirement F1: a saved claim shows up in the list as "Submitted" and opens by ID |
| 3 | Role and ownership checks (employee vs finance reviewer, no self-approval) | 1 | Self-approval case: Meena approving her own claim C-102 returns 403 |
| 4 | Approve and reject with the policy rules (receipt, category limit) | 1, 3 | Accepted case returns 200. Boundary case (Rs 1501) and missing receipt case return 409 |
| 5 | Detail page with review history (Detail screen) | 1, 4 | Requirement F2 and Q2: the history shows one entry per decision and survives a server restart |

Out of scope for this release:
1. Email or SMS notifications when a claim is approved or rejected
2. Multi-currency claims and currency conversion
3. Reimbursement payment and exporting reports for accounts

Revision or evidence link: https://github.com/MIIH2027/zeai-mih2026-sameer/tree/Project-Implementation/docs/evidence