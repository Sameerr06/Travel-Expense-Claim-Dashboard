# Transaction Check

The `review_claim` RPC:

1. Verifies the caller role.
2. Locks the target claim row.
3. Rechecks the submitted state and review preconditions.
4. Updates the claim status.
5. Inserts the corresponding history row.

The two writes run in one PostgreSQL transaction, so failure rolls back both.
