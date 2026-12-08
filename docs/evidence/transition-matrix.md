# Transition Matrix — Day 12

| Current State | Action | Target State | Permitted Role | Preconditions | HTTP Response | Database Effect |
|---|---|---|---|---|---|---|
| Submitted | Approve | Approved | finance_reviewer | Not self-review; receipt present; amount within policy | 200 | Update claim + insert one history row |
| Submitted | Reject | Rejected | finance_reviewer | Not self-review; nonblank comment | 200 | Update claim + insert one history row |
| Submitted | Approve | Unchanged | finance_reviewer | Receipt missing | 409 | No change |
| Submitted | Approve | Unchanged | finance_reviewer | Amount exceeds policy | 409 | No change |
| Submitted | Approve/Reject | Unchanged | finance_reviewer | Reviewer owns claim | 403 | No change |
| Submitted | Approve/Reject | Unchanged | employee | Wrong role | 403 | No change |
| Approved/Rejected | Approve/Reject | Unchanged | Any | Already decided | 409 | No change |
| Submitted | Reject | Unchanged | finance_reviewer | Missing or blank comment | 400 | No change |
