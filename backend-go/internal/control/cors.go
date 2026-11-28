package control

import (
	"net/http"
	"strings"
)

// Keep cross-origin credentialed requests explicit. Cloudflare Pages normally
// serves the browser on a single origin and forwards to this loopback API.
func (a API) originHeaders(w http.ResponseWriter, r *http.Request) bool {
	origin := r.Header.Get("Origin")
	if origin == "" {
		return true
	}
	preflight := r.Method == http.MethodOptions && r.Header.Get("Access-Control-Request-Method") != ""
	allowed := a.allowOrigin(r)
	w.Header().Add("Vary", "Origin")
	if !allowed {
		if preflight || (r.Method != http.MethodGet && r.Method != http.MethodHead) {
			fail(w, 403, "origin_rejected", "Nguồn yêu cầu không hợp lệ.")
			return false
		}
		return true
	}
	w.Header().Set("Access-Control-Allow-Origin", origin)
	w.Header().Set("Access-Control-Allow-Credentials", "true")
	if !preflight {
		return true
	}
	w.Header().Add("Vary", "Access-Control-Request-Method")
	w.Header().Add("Vary", "Access-Control-Request-Headers")
	switch r.Header.Get("Access-Control-Request-Method") {
	case "GET", "POST", "PUT", "PATCH", "DELETE":
	default:
		fail(w, 403, "origin_rejected", "Phương thức chưa được phép.")
		return false
	}
	for _, h := range strings.Split(r.Header.Get("Access-Control-Request-Headers"), ",") {
		switch strings.ToLower(strings.TrimSpace(h)) {
		case "", "accept", "accept-language", "content-language", "content-type", "x-csrf-token":
		default:
			fail(w, 403, "origin_rejected", "Header chưa được phép.")
			return false
		}
	}
	w.Header().Set("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE")
	w.Header().Set("Access-Control-Allow-Headers", "Accept, Accept-Language, Content-Language, Content-Type, X-CSRF-Token")
	w.Header().Set("Access-Control-Max-Age", "600")
	w.WriteHeader(http.StatusOK)
	return false
}
