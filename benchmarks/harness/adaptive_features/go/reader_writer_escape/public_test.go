package csv

import (
	"bytes"
	"reflect"
	"strings"
	"testing"
)

func TestEscapeRoundTripAndEncoding(t *testing.T) {
	var buf bytes.Buffer
	w := NewWriter(&buf)
	w.Escape = '\\'
	records := [][]string{
		{"plain", `say "hi"`, `C:\dir\file`},
		{`quote\and "x"`, "a,b", ""},
	}
	if err := w.WriteAll(records); err != nil {
		t.Fatalf("WriteAll() error = %v", err)
	}

	want := "plain,\"say \\\"hi\\\"\",C:\\dir\\file\n\"quote\\\\and \\\"x\\\"\",\"a,b\",\n"
	if got := buf.String(); got != want {
		t.Fatalf("output = %q, want %q", got, want)
	}

	r := NewReader(strings.NewReader(buf.String()))
	r.Escape = '\\'
	got, err := r.ReadAll()
	if err != nil {
		t.Fatalf("ReadAll() error = %v", err)
	}
	if !reflect.DeepEqual(got, records) {
		t.Fatalf("round-trip = %v, want %v", got, records)
	}
}
