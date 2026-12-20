# Force-quote callback for CSV writer

Extend package `csv` (in `reader.go`/`writer.go`) with a hook that lets callers force quoting of selected fields when writing CSV.

## Named API

- `ForceQuote func(field string) bool` field on `Writer`

## Behavior

- `NewWriter` leaves `ForceQuote` nil, preserving existing minimal quoting behavior.
- When `ForceQuote` is non-nil, `Write`/`WriteAll` call it exactly once for every field in the record, in order, with the original unescaped field string (before any quoting or quote escaping).
- If the callback returns `true`, the field is enclosed in double quotes even when it would not normally need quoting (including empty fields, plain text, and fields containing only the escape rune or `\.` handling).
- If the callback returns `false`, mandatory quoting is unaffected: fields containing the delimiter, quotes, CR/LF, `\.`, or a leading space are still quoted and escaped as before. The callback only adds quoting; it can never remove required quoting.
- Delimiter validation still happens first: if `Comma` is invalid, `Write` returns the delimiter error without calling `ForceQuote`.
- Existing behavior for custom `Comma`, `UseCRLF`, multiline fields, and quote doubling inside quoted fields is preserved.
