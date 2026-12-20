package csv

import (
	"bytes"
	"errors"
	"reflect"
	"strings"
	"testing"
	"unicode/utf8"
)

func TestEscapeRoundTripEdgeCases(t *testing.T) {
	records := [][]string{
		{"", `\`, `\\`, `\"`, `\n`, `a\"b`, `a,b`, "line\nbreak", `\.`, " lead", "trail "},
		{`é "x" \ y`, `a\\\"b`, `quote"`, `\quote`, `x\`, `a\b`, "multi\nline\\\"text"},
	}

	var buf bytes.Buffer
	w := NewWriter(&buf)
	w.Escape = '\\'
	if err := w.WriteAll(records); err != nil {
		t.Fatalf("WriteAll() error = %v", err)
	}

	r := NewReader(strings.NewReader(buf.String()))
	r.Escape = '\\'
	r.FieldsPerRecord = -1
	got, err := r.ReadAll()
	if err != nil {
		t.Fatalf("ReadAll() error = %v", err)
	}
	if !reflect.DeepEqual(got, records) {
		t.Fatalf("round-trip = %v, want %v\nencoded: %q", got, records, buf.String())
	}
}

func TestEscapeReaderSpecialSequences(t *testing.T) {
	r := NewReader(strings.NewReader(`"a\"b","c\\d","e\nf","g\h"` + "\n"))
	r.Escape = '\\'
	got, err := r.Read()
	if err != nil {
		t.Fatalf("Read() error = %v", err)
	}
	want := []string{`a"b`, `c\d`, `e\nf`, `g\h`}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("Read() = %q, want %q", got, want)
	}

	r2 := NewReader(strings.NewReader(`"a""b",c` + "\n"))
	r2.Escape = '\\'
	got, err = r2.Read()
	if err != nil {
		t.Fatalf("Read() doubled quotes error = %v", err)
	}
	if want := []string{`a"b`, "c"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("Read() doubled quotes = %q, want %q", got, want)
	}

	r3 := NewReader(strings.NewReader("\"a\\\nb\",c\n"))
	r3.Escape = '\\'
	got, err = r3.Read()
	if err != nil {
		t.Fatalf("Read() multiline error = %v", err)
	}
	if want := []string{"a\\\nb", "c"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("Read() multiline = %q, want %q", got, want)
	}

	r4 := NewReader(strings.NewReader(`a\b,c\` + "\n"))
	r4.Escape = '\\'
	got, err = r4.Read()
	if err != nil {
		t.Fatalf("Read() unquoted error = %v", err)
	}
	if want := []string{`a\b`, `c\`}; !reflect.DeepEqual(got, want) {
		t.Fatalf("Read() unquoted = %q, want %q", got, want)
	}

	r5 := NewReader(strings.NewReader("\"abc\\\"\""))
	r5.Escape = '\\'
	got, err = r5.Read()
	if err != nil {
		t.Fatalf("Read() escaped closing quote error = %v", err)
	}
	if want := []string{`abc"`}; !reflect.DeepEqual(got, want) {
		t.Fatalf("Read() escaped closing quote = %q, want %q", got, want)
	}

	r6 := NewReader(strings.NewReader(`"abc\`))
	r6.Escape = '\\'
	if _, err := r6.Read(); !errors.Is(err, ErrQuote) {
		t.Fatalf("Read() unterminated escape error = %v, want ErrQuote", err)
	}
}

func TestEscapeMultibyteRune(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	w.Escape = '§'
	record := []string{`a"b`, `c§d`, `e,f`}
	if err := w.Write(record); err != nil {
		t.Fatalf("Write() error = %v", err)
	}
	w.Flush()
	want := "\"a§\"b\",c§d,\"e,f\"\n"
	if got := buf.String(); got != want {
		t.Fatalf("output = %q, want %q", got, want)
	}

	r := NewReader(strings.NewReader(`"x§§y§"z§§"` + "\n"))
	r.Escape = '§'
	got, err := r.Read()
	if err != nil {
		t.Fatalf("Read() error = %v", err)
	}
	if want := []string{`x§y"z§`}; !reflect.DeepEqual(got, want) {
		t.Fatalf("Read() = %q, want %q", got, want)
	}

	r2 := NewReader(strings.NewReader(buf.String()))
	r2.Escape = '§'
	gotAll, err := r2.ReadAll()
	if err != nil {
		t.Fatalf("ReadAll() error = %v", err)
	}
	if !reflect.DeepEqual(gotAll, [][]string{record}) {
		t.Fatalf("round-trip = %q, want %q", gotAll, [][]string{record})
	}
}

func TestEscapeValidation(t *testing.T) {
	invalid := []rune{'"', '\r', '\n', utf8.RuneError, ',', rune(-1)}
	for _, esc := range invalid {
		r := NewReader(strings.NewReader("a,b\n"))
		r.Escape = esc
		if _, err := r.ReadAll(); err == nil || err.Error() != "csv: invalid field or comment delimiter" {
			t.Fatalf("Reader Escape=%q error = %v, want invalid delimiter error", esc, err)
		}

		var buf bytes.Buffer
		w := NewWriter(&buf)
		w.Escape = esc
		if err := w.Write([]string{"a"}); err == nil || err.Error() != "csv: invalid field or comment delimiter" {
			t.Fatalf("Writer Escape=%q error = %v, want invalid delimiter error", esc, err)
		}
	}

	var buf bytes.Buffer
	w := NewWriter(&buf)
	w.Comma = ';'
	w.Escape = ';'
	if err := w.Write([]string{"a"}); err == nil || err.Error() != "csv: invalid field or comment delimiter" {
		t.Fatalf("Writer Escape=Comma error = %v, want invalid delimiter error", err)
	}
	r := NewReader(strings.NewReader("a;b\n"))
	r.Comma = ';'
	r.Escape = ';'
	if _, err := r.Read(); err == nil || err.Error() != "csv: invalid field or comment delimiter" {
		t.Fatalf("Reader Escape=Comma error = %v, want invalid delimiter error", err)
	}
}

func TestEscapeWriterCRLF(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	w.Escape = '\\'
	w.UseCRLF = true
	record := []string{`a"b`, "line\nbreak"}
	if err := w.Write(record); err != nil {
		t.Fatalf("Write() error = %v", err)
	}
	w.Flush()
	want := "\"a\\\"b\",\"line\r\nbreak\"\r\n"
	if got := buf.String(); got != want {
		t.Fatalf("output = %q, want %q", got, want)
	}

	r := NewReader(strings.NewReader(buf.String()))
	r.Escape = '\\'
	got, err := r.ReadAll()
	if err != nil {
		t.Fatalf("ReadAll() error = %v", err)
	}
	if !reflect.DeepEqual(got, [][]string{record}) {
		t.Fatalf("round-trip = %q, want %q", got, [][]string{record})
	}
}

func TestEscapeDefaultRemainsRFC4180(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	if err := w.Write([]string{`a"b`, `c\d`, "e\nf"}); err != nil {
		t.Fatalf("Write() error = %v", err)
	}
	w.Flush()
	want := "\"a\"\"b\",c\\d,\"e\nf\"\n"
	if got := buf.String(); got != want {
		t.Fatalf("output = %q, want %q", got, want)
	}

	r := NewReader(strings.NewReader(want))
	got, err := r.ReadAll()
	if err != nil {
		t.Fatalf("ReadAll() error = %v", err)
	}
	if wantRec := [][]string{{`a"b`, `c\d`, "e\nf"}}; !reflect.DeepEqual(got, wantRec) {
		t.Fatalf("round-trip = %q, want %q", got, wantRec)
	}

	r2 := NewReader(strings.NewReader(`"a\b"` + "\n"))
	got, err = r2.ReadAll()
	if err != nil {
		t.Fatalf("ReadAll() backslash error = %v", err)
	}
	if wantRec := [][]string{{`a\b`}}; !reflect.DeepEqual(got, wantRec) {
		t.Fatalf("ReadAll() backslash = %q, want %q", got, wantRec)
	}
}
