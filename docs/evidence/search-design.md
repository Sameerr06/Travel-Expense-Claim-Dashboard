# Search Design

The claims list searches two project fields:

- `category`
- `description`

Matching is case-insensitive partial matching for each field. The service trims input and treats an
empty or whitespace-only value as no search. Search length is limited to 100 characters.

Database input is passed through Supabase filter methods rather than concatenated SQL. PostgreSQL
wildcard characters are escaped, and special-character-only input is expected to produce no match.
