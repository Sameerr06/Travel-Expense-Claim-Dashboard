# Pagination and Sorting Design

## Default sort

The default is `created_at desc`, with `id desc` as the tie-breaker.

## Allowlisted sort fields

- `created_at`
- `expense_date`
- `amount`
- `category`
- `id`

Only `asc` and `desc` directions are accepted. For stable ordering, `id` is used as a secondary sort
for every primary sort except `id`.

## Page bounds

- `page` minimum: 1
- `page_size` minimum: 1
- `page_size` maximum: 50

The repository calculates `range(start, end)` after search and filters. Adjacent stable pages do
not share IDs. A page beyond the final page returns an empty `items` array and the filtered total.
