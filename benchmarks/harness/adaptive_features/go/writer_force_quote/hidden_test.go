package csv

import (
	"bytes"
	"reflect"
	"strings"
	"testing"
)

func TestForceQuoteFalseKeepsMandatoryQuoting(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	record := []string{"a,b", `q"uote`, "", `\.`, " lead", "plain"}
	var seen []string
	w.ForceQuote = func(field string) bool {
		seen = append(seen, field)
		return false
	}

	if err := w.Write(record); err != nil {
		t.Fatalf("Write() error = %v", err)
	}
	w.Flush()
	want := "\"a,b\",\"q\"\"uote\",,\"\\.\",\" lead\",plain\n"
	if got := buf.String(); got != want {
		t.Fatalf("output = %q, want %q", got, want)
	}
	if !reflect.DeepEqual(seen, record) {
		t.Fatalf("ForceQuote calls = %v, want %v", seen, record)
	}
	if err := w.Error(); err != nil {
		t.Fatalf("Writer.Error() = %v", err)
	}
}

func TestForceQuoteCustomDelimiterAndCRLF(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	w.Comma = ';'
	w.UseCRLF = true
	record := []string{"a;b", "x", "ID7", "other", ""}
	var seen []string
	w.ForceQuote = func(field string) bool {
		seen = append(seen, field)
		return field == "x" || strings.HasPrefix(field, "ID")
	}

	if err := w.Write(record); err != nil {
		t.Fatalf("Write() error = %v", err)
	}
	w.Flush()
	want := "\"a;b\";\"x\";\"ID7\";other;\r\n"
	if got := buf.String(); got != want {
		t.Fatalf("output = %q, want %q", got, want)
	}
	if !reflect.DeepEqual(seen, record) {
		t.Fatalf("ForceQuote calls = %v, want %v", seen, record)
	}
}

func TestForceQuoteAllFieldsIncludingEmpty(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	w.ForceQuote = func(string) bool { return true }
	record := []string{"", "a", "a,b", `\.`}

	if err := w.Write(record); err != nil {
		t.Fatalf("Write() error = %v", err)
	}
	w.Flush()
	want := "\"\",\"a\",\"a,b\",\"\\.\"\n"
	if got := buf.String(); got != want {
		t.Fatalf("output = %q, want %q", got, want)
	}
}

func TestForceQuoteNotCalledForInvalidDelimiter(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	called := false
	w.ForceQuote = func(string) bool {
		called = true
		return true
	}
	w.Comma = '"'

	if err := w.Write([]string{"a"}); err == nil {
		t.Fatal("Write() error = nil, want invalid delimiter error")
	}
	if called {
		t.Fatal("ForceQuote was called despite invalid delimiter")
	}
}

func TestForceQuoteReceivesOriginalFields(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	record := []string{`a"b`, "line\nbreak", "please force me", "plain"}
	var seen []string
	w.ForceQuote = func(field string) bool {
		seen = append(seen, field)
		return strings.Contains(field, "force")
	}

	if err := w.Write(record); err != nil {
		t.Fatalf("Write() error = %v", err)
	}
	w.Flush()
	if !reflect.DeepEqual(seen, record) {
		t.Fatalf("ForceQuote calls = %v, want %v", seen, record)
	}
	got, err := NewReader(strings.NewReader(buf.String())).ReadAll()
	if err != nil {
		t.Fatalf("ReadAll() error = %v", err)
	}
	if !reflect.DeepEqual(got, [][]string{record}) {
		t.Fatalf("round-trip = %v, want %v", got, [][]string{record})
	}
	if !strings.Contains(buf.String(), `"please force me"`) {
		t.Fatalf("output %q does not contain forced quoted field", buf.String())
	}
}

func TestForceQuoteMultilineWithUseCRLF(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	w.UseCRLF = true
	w.ForceQuote = func(field string) bool { return field == "forced" }

	if err := w.Write([]string{"a\nb", "forced"}); err != nil {
		t.Fatalf("Write() error = %v", err)
	}
	w.Flush()
	want := "\"a\r\nb\",\"forced\"\r\n"
	if got := buf.String(); got != want {
		t.Fatalf("output = %q, want %q", got, want)
	}
}
