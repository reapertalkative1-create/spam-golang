// Package secrets preserves the v5 purpose/owner-bound Fernet envelope.
package secrets

import (
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"os"
	"runtime"
	"strings"
	"unicode"

	"github.com/fernet/fernet-go"
)

type Box struct{ keys []*fernet.Key }
type envelope struct {
	Version int    `json:"v"`
	Purpose string `json:"p"`
	Owner   string `json:"o"`
	Data    string `json:"d"`
}

func Load(raw, filename string) (*Box, error) {
	if filename != "" {
		f, err := os.Open(filename)
		if err != nil {
			return nil, errors.New("cannot open session key file")
		}
		defer f.Close()
		st, err := f.Stat()
		if err != nil || !st.Mode().IsRegular() || (runtime.GOOS != "windows" && st.Mode().Perm()&0077 != 0) {
			return nil, errors.New("unsafe session key file permissions or type")
		}
		data, err := io.ReadAll(io.LimitReader(f, 65537))
		if err != nil || len(data) > 65536 {
			return nil, errors.New("cannot read session key file")
		}
		raw = string(data) + " " + raw
	}
	b := &Box{}
	for _, v := range strings.FieldsFunc(raw, func(r rune) bool { return r == ',' || unicode.IsSpace(r) }) {
		decoded, err := base64.URLEncoding.DecodeString(v)
		if err != nil || len(decoded) != 32 {
			return nil, errors.New("invalid session encryption key")
		}
		var key fernet.Key
		copy(key[:], decoded)
		b.keys = append(b.keys, &key)
	}
	if len(b.keys) == 0 {
		return nil, nil
	}
	return b, nil
}
func (b *Box) Seal(purpose, owner, data string) (string, error) {
	raw, err := json.Marshal(envelope{1, purpose, owner, data})
	if err != nil {
		return "", err
	}
	encrypted, err := fernet.EncryptAndSign(raw, b.keys[0])
	return string(encrypted), err
}
func (b *Box) Open(purpose, owner, token string) (string, error) {
	raw := fernet.VerifyAndDecrypt([]byte(token), 0, b.keys)
	var env envelope
	if raw == nil || json.Unmarshal(raw, &env) != nil || env.Version != 1 || env.Purpose != purpose || env.Owner != owner {
		return "", errors.New("protected record unreadable")
	}
	return env.Data, nil
}
