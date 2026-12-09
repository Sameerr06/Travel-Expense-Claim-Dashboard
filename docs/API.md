# Claims List API Contract

## `GET /api/claims`

Returns the claims visible to the authenticated employee or finance reviewer.

### Query parameters

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `search` | string | none | 0–100 characters; trimmed; searches category and description; blank means no search |
| `status` | enum | none | `Submitted`, `Approved`, or `Rejected` |
| `category` | enum | none | Existing category from `expense_policies` |
| `date_from` | ISO date | none | Included expenses on or after this date |
| `date_to` | ISO date | none | Included expenses on or before this date |
| `sort` | enum | `created_at` | `created_at`, `expense_date`, `amount`, `category`, or `id` |
| `direction` | enum | `desc` | `asc` or `desc` |
| `page` | integer | `1` | Minimum `1` |
| `page_size` | integer | `10` | Minimum `1`, maximum `50` |

Search, status, category, and date filters are combined with AND logic. Filter changes start at page 1.
Sorting always uses the allowlisted primary field followed by `id` as a deterministic tie-breaker.

### Response

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "page_size": 10
}
```

- `items`: claims for the requested page.
- `total`: count after search and filters, before slicing.
- `page`: current 1-based page.
- `page_size`: requested and bounded page size.

Invalid status, category, date range, sort, direction, page, or page-size values return the standard
Day 12 error envelope with HTTP `400`.

Unknown query parameter names are ignored and do not alter SQL structure or active project filters.
