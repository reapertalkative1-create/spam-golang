package control

import (
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
)

type telegramConfig struct {
	ID   int32  `json:"api_id"`
	Hash string `json:"api_hash"`
}

func (c *telegramConfig) valid() bool {
	c.Hash = strings.ToLower(strings.TrimSpace(c.Hash))
	if c.ID < 1 || len(c.Hash) != 32 {
		return false
	}
	_, err := hex.DecodeString(c.Hash)
	return err == nil
}

func (a API) telegramSetting(w http.ResponseWriter, r *http.Request, s session) {
	ctx := r.Context()
	var config telegramConfig
	var updated time.Time
	var ciphertext string
	if r.Method == "GET" {
		err := a.DB.QueryRow(ctx, "SELECT value_ciphertext,updated_at FROM application_settings WHERE key='telegram_api'").Scan(&ciphertext, &updated)
		if errors.Is(err, pgx.ErrNoRows) {
			write(w, 200, map[string]any{"configured": false, "api_id": nil, "updated_at": nil})
			return
		}
		if err != nil {
			dbError(w)
			return
		}
	}
	if a.Box == nil {
		fail(w, 503, "encryption_not_configured", "Chưa có khóa mã hóa cấu hình Telegram.")
		return
	}
	if r.Method == "GET" {
		raw, err := a.Box.Open("app_setting", "telegram_api", ciphertext)
		if err != nil || json.Unmarshal([]byte(raw), &config) != nil || !config.valid() {
			fail(w, 409, "telegram_api_unreadable", "Không đọc được API Telegram đã lưu. Kiểm tra khóa mã hóa.")
			return
		}
	} else {
		body := json.NewDecoder(http.MaxBytesReader(w, r.Body, 4096))
		body.DisallowUnknownFields()
		if body.Decode(&config) != nil || body.Decode(&struct{}{}) != io.EOF || !config.valid() {
			invalid(w)
			return
		}
		data, err := json.Marshal(config)
		if err != nil {
			dbError(w)
			return
		}
		ciphertext, err = a.Box.Seal("app_setting", "telegram_api", string(data))
		if err != nil {
			fail(w, 500, "encryption_failed", "Không lưu được cấu hình đã mã hóa.")
			return
		}
		err = a.DB.QueryRow(ctx, `WITH changed AS (
 INSERT INTO application_settings(key,value_ciphertext,updated_at) VALUES('telegram_api',$1,now())
 ON CONFLICT(key) DO UPDATE SET value_ciphertext=excluded.value_ciphertext,updated_at=excluded.updated_at RETURNING updated_at),
 audit AS (INSERT INTO audit_logs(occurred_at,actor_user_id,actor_username,action,details,request_id)
 SELECT now(),id,username,'settings.telegram_api_saved','{"configured":true}',$3 FROM users WHERE id=$2)
 SELECT updated_at FROM changed`, ciphertext, s.UserID, w.Header().Get("X-Request-ID")).Scan(&updated)
		if err != nil {
			dbError(w)
			return
		}
	}
	write(w, 200, map[string]any{"configured": true, "api_id": config.ID, "updated_at": updated})
}
