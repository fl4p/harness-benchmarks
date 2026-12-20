package csv

import (
	"reflect"
	"strings"
	"testing"
)

func TestReaderHeaderAndReadMap(t *testing.T) {
	input := "name,age,email\nAlice,30,alice@example.com\nBob,25,bob@example.com\n"
	r := NewReader(strings.NewReader(input))

	header, err := r.ReadHeader()
	if err != nil {
		t.Fatalf("ReadHeader() error = %v", err)
	}
	wantHeader := []string{"name", "age", "email"}
	if !reflect.DeepEqual(header, wantHeader) {
		t.Fatalf("ReadHeader() = %v, want %v", header, wantHeader)
	}
	if got := r.Header(); !reflect.DeepEqual(got, wantHeader) {
		t.Fatalf("Header() = %v, want %v", got, wantHeader)
	}

	rec, err := r.ReadMap()
	if err != nil {
		t.Fatalf("ReadMap() error = %v", err)
	}
	wantRec := map[string]string{"name": "Alice", "age": "30", "email": "alice@example.com"}
	if !reflect.DeepEqual(rec, wantRec) {
		t.Fatalf("ReadMap() = %v, want %v", rec, wantRec)
	}

	maps, err := r.ReadAllMaps()
	if err != nil {
		t.Fatalf("ReadAllMaps() error = %v", err)
	}
	wantMaps := []map[string]string{{"name": "Bob", "age": "25", "email": "bob@example.com"}}
	if !reflect.DeepEqual(maps, wantMaps) {
		t.Fatalf("ReadAllMaps() = %v, want %v", maps, wantMaps)
	}
}

func TestReaderReadAllMapsAutoHeader(t *testing.T) {
	input := "id,city\n1,Paris\n2,Rome\n"
	r := NewReader(strings.NewReader(input))

	maps, err := r.ReadAllMaps()
	if err != nil {
		t.Fatalf("ReadAllMaps() error = %v", err)
	}
	want := []map[string]string{
		{"id": "1", "city": "Paris"},
		{"id": "2", "city": "Rome"},
	}
	if !reflect.DeepEqual(maps, want) {
		t.Fatalf("ReadAllMaps() = %v, want %v", maps, want)
	}
	if got := r.Header(); !reflect.DeepEqual(got, []string{"id", "city"}) {
		t.Fatalf("Header() = %v, want [id city]", got)
	}
}
