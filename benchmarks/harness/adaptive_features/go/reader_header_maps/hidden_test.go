package csv

import (
	"errors"
	"io"
	"reflect"
	"strings"
	"testing"
)

func TestHeaderMapDuplicateHeaderRejected(t *testing.T) {
	r := NewReader(strings.NewReader("a,b,a\n1,2,3\n"))
	if got := r.Header(); got != nil {
		t.Fatalf("Header() before read = %v, want nil", got)
	}
	if _, err := r.ReadHeader(); !errors.Is(err, ErrDuplicateHeader) {
		t.Fatalf("ReadHeader() error = %v, want ErrDuplicateHeader", err)
	}
	if got := r.Header(); got != nil {
		t.Fatalf("Header() after duplicate error = %v, want nil", got)
	}
}

func TestReadMapAutoHeaderWithReuseRecord(t *testing.T) {
	r := NewReader(strings.NewReader("id,name\n1,A\n2,B\n"))
	r.ReuseRecord = true

	m1, err := r.ReadMap()
	if err != nil {
		t.Fatalf("first ReadMap() error = %v", err)
	}
	if !reflect.DeepEqual(m1, map[string]string{"id": "1", "name": "A"}) {
		t.Fatalf("first ReadMap() = %v", m1)
	}
	m2, err := r.ReadMap()
	if err != nil {
		t.Fatalf("second ReadMap() error = %v", err)
	}
	if !reflect.DeepEqual(m2, map[string]string{"id": "2", "name": "B"}) {
		t.Fatalf("second ReadMap() = %v", m2)
	}
	if m1["name"] != "A" {
		t.Fatalf("first map mutated after second read: %v", m1)
	}

	h := r.Header()
	h[0] = "mutated"
	if got := r.Header(); !reflect.DeepEqual(got, []string{"id", "name"}) {
		t.Fatalf("Header() = %v after mutating returned slice", got)
	}

	r2 := NewReader(strings.NewReader("x,y\n1,2\n"))
	hdr, err := r2.ReadHeader()
	if err != nil {
		t.Fatalf("ReadHeader() error = %v", err)
	}
	hdr[1] = "changed"
	if got := r2.Header(); !reflect.DeepEqual(got, []string{"x", "y"}) {
		t.Fatalf("Header() = %v after mutating ReadHeader result", got)
	}
	m, err := r2.ReadMap()
	if err != nil {
		t.Fatalf("ReadMap() error = %v", err)
	}
	if m["y"] != "2" {
		t.Fatalf("ReadMap() = %v, want y=2", m)
	}
}

func TestReadMapFieldCountHandling(t *testing.T) {
	r := NewReader(strings.NewReader("a,b\n1,2,3\n4,5\n"))
	if _, err := r.ReadMap(); !errors.Is(err, ErrFieldCount) {
		t.Fatalf("ReadMap() long row error = %v, want ErrFieldCount", err)
	}
	m, err := r.ReadMap()
	if err != nil {
		t.Fatalf("ReadMap() after bad row error = %v", err)
	}
	if !reflect.DeepEqual(m, map[string]string{"a": "4", "b": "5"}) {
		t.Fatalf("ReadMap() = %v, want a=4 b=5", m)
	}

	r2 := NewReader(strings.NewReader("a,b\n1\n2,3\n"))
	if _, err := r2.ReadHeader(); err != nil {
		t.Fatalf("ReadHeader() error = %v", err)
	}
	r2.FieldsPerRecord = -1
	if _, err := r2.ReadMap(); !errors.Is(err, ErrFieldCount) {
		t.Fatalf("ReadMap() short row error = %v, want ErrFieldCount", err)
	}
	m, err = r2.ReadMap()
	if err != nil {
		t.Fatalf("ReadMap() after short row error = %v", err)
	}
	if !reflect.DeepEqual(m, map[string]string{"a": "2", "b": "3"}) {
		t.Fatalf("ReadMap() = %v, want a=2 b=3", m)
	}

	r3 := NewReader(strings.NewReader("a,b\n1,2\n"))
	r3.FieldsPerRecord = 3
	if _, err := r3.ReadHeader(); !errors.Is(err, ErrFieldCount) {
		t.Fatalf("ReadHeader() mismatch error = %v, want ErrFieldCount", err)
	}
	if got := r3.Header(); got != nil {
		t.Fatalf("Header() after mismatch = %v, want nil", got)
	}
}

func TestReadAllMapsEmptyAndErrors(t *testing.T) {
	maps, err := NewReader(strings.NewReader("")).ReadAllMaps()
	if err != nil || len(maps) != 0 {
		t.Fatalf("ReadAllMaps() on empty input = %v, %v; want empty, nil", maps, err)
	}

	r := NewReader(strings.NewReader("a,b\n"))
	maps, err = r.ReadAllMaps()
	if err != nil || len(maps) != 0 {
		t.Fatalf("ReadAllMaps() on header-only input = %v, %v; want empty, nil", maps, err)
	}
	if got := r.Header(); !reflect.DeepEqual(got, []string{"a", "b"}) {
		t.Fatalf("Header() = %v, want [a b]", got)
	}

	r2 := NewReader(strings.NewReader("a,b\n"))
	if _, err := r2.ReadMap(); !errors.Is(err, io.EOF) {
		t.Fatalf("ReadMap() on header-only input error = %v, want io.EOF", err)
	}

	r3 := NewReader(strings.NewReader("a,b\n1,2\n\"unterminated\n"))
	maps, err = r3.ReadAllMaps()
	if err == nil || !errors.Is(err, ErrQuote) {
		t.Fatalf("ReadAllMaps() parse error = %v, want ErrQuote", err)
	}
	if maps != nil {
		t.Fatalf("ReadAllMaps() result on error = %v, want nil", maps)
	}
}

func TestReadHeaderVariableFieldsAndEmptyNames(t *testing.T) {
	r := NewReader(strings.NewReader("A,a,,b\n1,2,3,4\n"))
	r.FieldsPerRecord = -1
	h, err := r.ReadHeader()
	if err != nil {
		t.Fatalf("ReadHeader() error = %v", err)
	}
	if !reflect.DeepEqual(h, []string{"A", "a", "", "b"}) {
		t.Fatalf("ReadHeader() = %v", h)
	}
	if r.FieldsPerRecord != 4 {
		t.Fatalf("FieldsPerRecord = %d, want 4", r.FieldsPerRecord)
	}
	m, err := r.ReadMap()
	if err != nil {
		t.Fatalf("ReadMap() error = %v", err)
	}
	want := map[string]string{"A": "1", "a": "2", "": "3", "b": "4"}
	if !reflect.DeepEqual(m, want) {
		t.Fatalf("ReadMap() = %v, want %v", m, want)
	}

	r2 := NewReader(strings.NewReader(",\n1,2\n"))
	if _, err := r2.ReadHeader(); !errors.Is(err, ErrDuplicateHeader) {
		t.Fatalf("ReadHeader() duplicate empty names error = %v, want ErrDuplicateHeader", err)
	}
}
