package secrets

import (
	"crypto/rand"
	"encoding/base64"
	"os"
	"path/filepath"
	"runtime"
	"testing"
)

func fixtureKey() string {
	var bytes [32]byte
	rand.Read(bytes[:])
	return base64.URLEncoding.EncodeToString(bytes[:])
}
func TestOwnerBindingAndKeyOrder(t *testing.T) {
	first, second := fixtureKey(), fixtureKey()
	prior, _ := Load(second, "")
	both, _ := Load(first+","+second, "")
	current, _ := Load(first, "")
	saved, err := prior.Seal("setting", "x", "synthetic")
	if err != nil {
		t.Fatal(err)
	}
	value, err := both.Open("setting", "x", saved)
	if value != "synthetic" || err != nil {
		t.Fatal("old key could not read fixture")
	}
	if _, err = both.Open("setting", "y", saved); err == nil {
		t.Fatal("accepted wrong owner")
	}
	if _, err = both.Open("session", "x", saved); err == nil {
		t.Fatal("accepted wrong purpose")
	}
	saved, err = both.Seal("setting", "x", "updated")
	if err != nil {
		t.Fatal(err)
	}
	if _, err = current.Open("setting", "x", saved); err != nil {
		t.Fatal("did not seal with first key")
	}
	if _, err = prior.Open("setting", "x", saved); err == nil {
		t.Fatal("accepted wrong key")
	}
}
func TestProtectedKeyFile(t *testing.T) {
	p := filepath.Join(t.TempDir(), "fixture-key")
	if err := os.WriteFile(p, []byte(fixtureKey()), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := Load("", p); err != nil {
		t.Fatal(err)
	}
	if runtime.GOOS != "windows" {
		if err := os.Chmod(p, 0644); err != nil {
			t.Fatal(err)
		}
		if _, err := Load("", p); err == nil {
			t.Fatal("world-readable key accepted")
		}
	}
}
