package control

import (
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestUnauthenticatedRequestsNeverReachDatabase(t *testing.T) {
	h := (API{}).Handler(nil)
	for _, path := range []string{"/api/auth/me", "/api/jobs", "/api/users", "/api/audit", "/api/queue/metrics"} {
		w := httptest.NewRecorder()
		h.ServeHTTP(w, httptest.NewRequest("GET", path, nil))
		if w.Code != http.StatusUnauthorized || w.Header().Get("Cache-Control") != "no-store" {
			t.Fatalf("%s returned %d", path, w.Code)
		}
	}
}
func TestProfileStaysPrivate(t *testing.T) {
	w := httptest.NewRecorder()
	(API{}).Handler(nil).ServeHTTP(w, httptest.NewRequest("GET", "/debug/pprof/", nil))
	if w.Code != 404 {
		t.Fatal(w.Code)
	}
}

func TestCredentialedOrigins(t *testing.T) {
	h := (API{Origins: []string{"https://preview.example"}}).Handler(nil)
	for _, tc := range []struct {
		origin, method, header string
		want                   int
	}{
		{"https://preview.example", "OPTIONS", "content-type, x-csrf-token", 200},
		{"https://preview.example", "OPTIONS", "x-unlisted", 403},
		{"https://different.example", "OPTIONS", "content-type", 403},
		{"https://different.example", "POST", "", 403},
	} {
		r := httptest.NewRequest(tc.method, "http://127.0.0.1/api/auth/login", nil)
		r.Header.Set("Origin", tc.origin)
		if tc.method == "OPTIONS" {
			r.Header.Set("Access-Control-Request-Method", "POST")
			r.Header.Set("Access-Control-Request-Headers", tc.header)
		}
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		if w.Code != tc.want {
			t.Fatalf("%s %s returned %d", tc.method, tc.origin, w.Code)
		}
		if tc.want == 200 && (w.Header().Get("Access-Control-Allow-Origin") != tc.origin || w.Header().Get("Access-Control-Allow-Credentials") != "true") {
			t.Fatal("preflight did not allow the configured dashboard")
		}
	}
}
