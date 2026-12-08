# Audit History Design

Each successful claim review creates a `claim_reviews` row containing:

- Claim ID
- Authenticated reviewer ID
- Decision
- Previous state
- New state
- Action
- Safe optional comment
- Server-generated timestamp

History is returned oldest-first. Claim owners may read their own claim history, finance
reviewers may read claim history, and normal application users cannot create, update, or delete
history rows.
