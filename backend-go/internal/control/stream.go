package control

import (
	"context"
	"encoding/json"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"time"

	"github.com/coder/websocket"
	"github.com/coder/websocket/wsjson"
	"github.com/jackc/pgx/v5/pgtype"
)

type cursor struct {
	Audit int64     `json:"audit"`
	Job   time.Time `json:"job"`
	JobID string    `json:"job_id"`
}

func (a API) allowOrigin(r *http.Request) bool {
	raw := r.Header.Get("Origin")
	if raw == "" {
		return true
	}
	origin, err := url.Parse(raw)
	if err != nil || (origin.Scheme != "http" && origin.Scheme != "https") || origin.User != nil || origin.Host == "" || origin.Path != "" || origin.RawQuery != "" || origin.Fragment != "" {
		return false
	}
	if strings.EqualFold(origin.Host, r.Host) {
		return true
	}
	for _, allowed := range a.Origins {
		if raw == strings.TrimSpace(allowed) {
			return true
		}
	}
	return false
}
func (a API) stream(w http.ResponseWriter, r *http.Request) {
	if !a.allowOrigin(r) {
		fail(w, 403, "origin_rejected", "Nguồn yêu cầu không hợp lệ.")
		return
	}
	cookie, err := r.Cookie("tfcc_session")
	if err != nil {
		unauthorized(w)
		return
	}
	session, err := a.loadSession(r.Context(), cookie.Value)
	if err != nil {
		unauthorized(w)
		return
	}
	var pos cursor
	pos.Job = time.Now().UTC()
	q := r.URL.Query()
	resume := q.Has("audit")
	if resume {
		pos.Audit, err = strconv.ParseInt(q.Get("audit"), 10, 64)
		if err != nil {
			invalid(w)
			return
		}
		if value := q.Get("job"); value != "" {
			t, e := time.Parse(time.RFC3339Nano, value)
			if e == nil {
				pos.Job = t
			}
		}
		pos.JobID = q.Get("job_id")
		if pos.JobID != "" {
			var id pgtype.UUID
			if id.Scan(pos.JobID) != nil {
				invalid(w)
				return
			}
		}
	}
	var hello feed
	if !resume {
		hello, err = a.recent(r.Context(), session.Role, 50)
		if err != nil {
			dbError(w)
			return
		}
		if json.Unmarshal(hello.Cursor, &pos) != nil {
			dbError(w)
			return
		}
	} else {
		hello.Events = json.RawMessage("[]")
		hello.Cursor, _ = json.Marshal(pos)
	}
	// Origin has been validated against exact configured origins above.
	c, err := websocket.Accept(w, r, &websocket.AcceptOptions{InsecureSkipVerify: true})
	if err != nil {
		return
	}
	defer c.CloseNow()
	ctx := c.CloseRead(r.Context())
	send := func(msg any) error {
		deadline, cancel := context.WithTimeout(ctx, 4*time.Second)
		defer cancel()
		return wsjson.Write(deadline, c, msg)
	}
	if send(map[string]any{"type": "hello", "events": hello.Events, "cursor": hello.Cursor, "role": session.Role}) != nil {
		return
	}
	tick := time.NewTicker(time.Second)
	defer tick.Stop()
	checked, sent := time.Now(), time.Now()
	for {
		select {
		case <-ctx.Done():
			return
		case now := <-tick.C:
			if now.Sub(checked) >= 30*time.Second {
				live, e := a.loadSession(ctx, cookie.Value)
				if e != nil || live.Role != session.Role {
					c.Close(4401, "")
					return
				}
				checked = now
			}
			id := pos.JobID
			if id == "" {
				id = "ffffffff-ffff-ffff-ffff-ffffffffffff"
			}
			deadline, cancel := context.WithTimeout(ctx, 3*time.Second)
			var next feed
			err := a.DB.QueryRow(deadline, afterSQL, session.Role, pos.Audit, pos.Job, id).Scan(&next)
			cancel()
			if err != nil {
				c.Close(websocket.StatusInternalError, "")
				return
			}
			if err = json.Unmarshal(next.Cursor, &pos); err != nil {
				return
			}
			if string(next.Events) != "[]" {
				err = send(map[string]any{"type": "events", "events": next.Events, "cursor": pos})
				sent = now
			} else if now.Sub(sent) >= 20*time.Second {
				err = send(map[string]any{"type": "ping", "cursor": pos})
				sent = now
			}
			if err != nil {
				return
			}
		}
	}
}
