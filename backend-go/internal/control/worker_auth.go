package control

import (
	"context"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"errors"
	"net"
	"net/http"
	"strings"
	"sync"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgtype"
)

type workerContextKey struct{}
type workerIdentity struct{ ID, Name string }
type workerFailures struct {
	mu        sync.Mutex
	peers     map[string][]time.Time
	limit     int
	window    time.Duration
	nextSweep time.Time
}

// Bound both per-peer observations and the number of peer addresses in RAM.
func (f *workerFailures) limited(peer string, record bool) bool {
	f.mu.Lock()
	defer f.mu.Unlock()
	now := time.Now()
	cutoff := now.Add(-f.window)
	if !now.Before(f.nextSweep) {
		for ip, events := range f.peers {
			if !events[len(events)-1].After(cutoff) {
				delete(f.peers, ip)
			}
		}
		f.nextSweep = now.Add(f.window)
	}
	events := f.peers[peer]
	for len(events) > 0 && !events[0].After(cutoff) {
		events = events[1:]
	}
	if len(events) >= f.limit || len(events) == 0 && len(f.peers) >= 4096 {
		return true
	}
	if record {
		f.peers[peer] = append(events, now)
	} else if len(events) == 0 {
		delete(f.peers, peer)
	}
	return false
}

func (a API) workerAccess(next http.Handler) http.Handler {
	failures := workerFailures{peers: map[string][]time.Time{}, limit: a.WorkerFailureLimit, window: time.Duration(a.Login.Window) * time.Second}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		peer, _, _ := net.SplitHostPort(r.RemoteAddr)
		if failures.limited(peer, false) {
			fail(w, 429, "too_many_attempts", "Quá nhiều lần xác thực thất bại.")
			return
		}
		deny := func() {
			failures.limited(peer, true)
			fail(w, 401, "invalid_credential", "Credential không hợp lệ.")
		}
		scheme, credential, _ := strings.Cut(r.Header.Get("Authorization"), " ")
		head, _, ok := strings.Cut(credential, ".")
		var id pgtype.UUID
		if !strings.EqualFold(scheme, "Bearer") || len(credential) > 200 || !ok || !strings.HasPrefix(head, "tfw_") || id.Scan(strings.TrimPrefix(head, "tfw_")) != nil {
			deny()
			return
		}
		var who workerIdentity
		var current, previous string
		var revoked bool
		ctx, cancel := context.WithTimeout(r.Context(), 3*time.Second)
		err := a.DB.QueryRow(ctx, `SELECT id::text,name,credential_hash,coalesce(CASE WHEN previous_valid_until>now() THEN previous_credential_hash END,''),revoked_at IS NOT NULL FROM workers WHERE id=$1`, id).Scan(&who.ID, &who.Name, &current, &previous, &revoked)
		cancel()
		if errors.Is(err, pgx.ErrNoRows) {
			deny()
			return
		}
		if err != nil {
			dbError(w)
			return
		}
		hash := sha256.Sum256([]byte(credential))
		shown := []byte(hex.EncodeToString(hash[:]))
		matches := subtle.ConstantTimeCompare(shown, []byte(current)) | subtle.ConstantTimeCompare(shown, []byte(previous))
		if matches == 0 {
			deny()
			return
		}
		if revoked {
			fail(w, 403, "worker_revoked", "Credential của worker đã bị thu hồi.")
			return
		}
		next.ServeHTTP(w, r.WithContext(context.WithValue(r.Context(), workerContextKey{}, who)))
	})
}
