# Filter Checks

| Check | Result |
|---|---|
| Status filter only | Returns matching status |
| Category filter only | Returns matching category |
| Status + category + search | Combined with AND |
| Invalid status | HTTP 400 |
| Invalid category | HTTP 400 |
| Reverse date range | HTTP 400 |
| Browser refresh | URL parameters restore controls and page request |
| Clear all | Removes search/filter/sort/pagination URL state |
| Filter change | Browser resets page to 1 |
| Expense date range | Returns IDs inside the inclusive range |
| Reversed date range | HTTP 400 |
| Unknown query parameter | Ignored by API and documented |
