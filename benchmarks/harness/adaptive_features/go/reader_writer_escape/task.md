# Configurable escape rune for CSV quoted fields

Extend package `csv` (in `reader.go`/`writer.go`) so callers can use a single escape rune (for example `\`) inside quoted fields instead of RFC 4180 quote doubling.

## Named API

- `Escape rune` field on `Reader`
- `Escape rune` field on `Writer`

## Behavior

- `NewReader` and `NewWriter` leave `Escape` at `0`, which keeps the existing RFC 4180 behavior unchanged: quoted quotes are doubled when writing and `""` is unescaped when reading; backslashes and other runes are ordinary data.
- A nonzero `Escape` must be a valid rune and must not be `\r`, `\n`, `'"'`, the Unicode replacement character (`utf8.RuneError`), or equal to `Comma`. Validation happens when reading/writing, and an invalid value returns the same delimiter error used for invalid `Comma`/`Comment` (`csv: invalid field or comment delimiter`). Multi-byte runes are supported.
- When `Escape` is nonzero, inside a quoted field on `Reader` the escape rune followed by `"` or by another escape rune produces that literal rune. An escape rune followed by any other rune is kept literally together with that following rune (for example `\n` remains a backslash and `n`, not a newline), and an escape rune at the end of a line inside a multiline quoted field is also kept literally. The escape rune is not special in unquoted fields.
- Doubled quotes (`""`) remain accepted inside quoted fields when reading, even when `Escape` is nonzero.
- When `Escape` is nonzero, `Writer` still quotes fields that require quoting, and inside a quoted field it writes the escape rune before `"` and before another escape rune instead of doubling quotes. Other characters (including commas and CR/LF) are written as before, preserving `UseCRLF` behavior. Writer and Reader with the same `Escape` round-trip fields containing quotes, escape runes, delimiters, spaces, and newlines.
- Escape runs at the end of input inside an unterminated quoted field still produce `ErrQuote` under default `LazyQuotes = false`, matching normal missing-quote behavior.
