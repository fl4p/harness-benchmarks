package csv

import (
	"bytes"
	"testing"
)

func TestWriterForceQuoteBasic(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	w.ForceQuote = func(field string) bool {
		return field == "42"
	}

	records := [][]string{
		{"id", "label", "value"},
		{"7", "widget", "42"},
	}
	if err := w.WriteAll(records); err != nil {
		t.Fatalf("WriteAll() error = %v", err)
	}

	want := "id,label,value\n7,widget,\"42\"\n"
	if got := buf.String(); got != want {
		t.Fatalf("output = %q, want %q", got, want)
	}
}
