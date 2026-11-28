package control

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/url"
	"time"
)

// A plain v5 instance would accept work before an administrator reviews its
// recipients. Verify the staging companion and its database before dispatch.
func (a API) legacyReady(parent context.Context, origin *url.URL, client *http.Client) bool {
	ctx, cancel := context.WithTimeout(parent, 2*time.Second)
	defer cancel()
	var id string
	if a.DB.QueryRow(ctx, "SELECT installation_id::text FROM devyn_go_identity WHERE singleton").Scan(&id) != nil {
		return false
	}
	req, err := http.NewRequestWithContext(ctx, "GET", origin.JoinPath("/_internal/devyn/review-capability").String(), nil)
	if err != nil {
		return false
	}
	res, err := client.Do(req)
	if err != nil {
		return false
	}
	defer res.Body.Close()
	var info struct {
		Protocol     int    `json:"protocol"`
		Installation string `json:"installation_id"`
	}
	return res.StatusCode == 200 && json.NewDecoder(io.LimitReader(res.Body, 1024)).Decode(&info) == nil && info.Protocol == 1 && info.Installation == id
}

func localClient() *http.Client {
	transport := http.DefaultTransport.(*http.Transport).Clone()
	transport.Proxy = nil
	transport.MaxIdleConnsPerHost = 4
	transport.ResponseHeaderTimeout = 2 * time.Minute
	return &http.Client{Transport: transport, CheckRedirect: func(*http.Request, []*http.Request) error { return errors.New("redirect refused") }}
}
