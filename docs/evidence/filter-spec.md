# Filter Specification

The claims list supports these combined filters:

| Parameter | Valid Values | Behavior |
|---|---|---|
| `status` | Submitted, Approved, Rejected | Exact match |
| `category` | Expense-policy categories | Exact match |
| `date_from` | ISO date | Expense date at or after value |
| `date_to` | ISO date | Expense date at or before value |

All active filters use AND logic with search. `date_from` must not be later than `date_to`.
Changing a filter or search resets `page` to 1.
