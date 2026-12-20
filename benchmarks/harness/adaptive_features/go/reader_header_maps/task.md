# Header-keyed CSV map reading

Extend package `csv` (in `reader.go`/`writer.go`) so callers can read a CSV file with a header row directly into maps keyed by column name.

## Named API

- `var ErrDuplicateHeader = errors.New("csv: duplicate header field")`
- `func (r *Reader) Header() []string`
- `func (r *Reader) ReadHeader() ([]string, error)`
- `func (r *Reader) ReadMap() (map[string]string, error)`
- `func (r *Reader) ReadAllMaps() ([]map[string]string, error)`

## Behavior

- `ReadHeader` reads the next record as the header row, stores a copy of it, and returns a copy. If two header names are equal (exact, case-sensitive match), `ReadHeader` returns an error wrapping `ErrDuplicateHeader`, does not install a header, and leaves any previously stored header unchanged. Empty header names are allowed as long as they are not duplicated.
- After a successful `ReadHeader`, `FieldsPerRecord` is set to the number of header fields, so later rows must have exactly that many fields. If the reader was configured with a conflicting positive `FieldsPerRecord`, or parsing fails, `ReadHeader` returns the underlying error and does not install a header.
- `Header` returns a copy of the stored header, or `nil` before a header has been read. Mutating a slice returned by `Header`, `ReadHeader`, or `ReadMap` maps must not affect reader state.
- `ReadMap` reads the next record and returns a newly allocated `map[string]string`. If no header has been read yet, it reads the header first. A record whose field count does not match the header length is rejected with an error wrapping `ErrFieldCount` (even if `FieldsPerRecord` was changed afterward to allow variable fields). On `io.EOF`, `ReadMap` returns `nil, io.EOF`.
- `ReadAllMaps` reads the header if needed and then all remaining records as maps. End of input is not an error: it returns an empty result and `nil` for empty input or header-only input. On any parse or field-count error it returns `nil` and the error, matching `ReadAll`.
- Map reads work correctly with `ReuseRecord = true`, and `ReadMap`/`ReadAllMaps` must not panic on short rows.
