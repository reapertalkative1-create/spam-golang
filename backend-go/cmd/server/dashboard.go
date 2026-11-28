package main

import (
	"io/fs"
	"net/http"
	"os"
	"path"
	"strings"
)

// Serve only the public Vite output. Pages-specific server scripts and internal
// endpoints are never returned as static files.
func withDashboard(api http.Handler, root *os.Root) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		p := strings.TrimPrefix(r.URL.Path, "/")
		top, _, _ := strings.Cut(p, "/")
		switch top {
		case "api", "health", "debug", "_internal":
			api.ServeHTTP(w, r)
			return
		}
		if r.Method != "GET" && r.Method != "HEAD" {
			http.NotFound(w, r)
			return
		}
		name := "index.html"
		switch {
		case strings.HasPrefix(p, "assets/") && fs.ValidPath(p) && path.Base(p) == strings.TrimPrefix(p, "assets/"),
			p == "devyn.svg", p == "version.json":
			name = p
		case p != "" && (!fs.ValidPath(strings.TrimSuffix(p, "/")) || strings.ContainsAny(p, "._\\")):
			http.NotFound(w, r)
			return
		}
		file, err := root.Open(name)
		if err != nil {
			http.NotFound(w, r)
			return
		}
		defer file.Close()
		info, err := file.Stat()
		if err != nil || !info.Mode().IsRegular() {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Cache-Control", "no-cache")
		w.Header().Set("X-Frame-Options", "DENY")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		http.ServeContent(w, r, name, info.ModTime(), file)
	})
}
