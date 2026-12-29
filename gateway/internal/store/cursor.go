package store

import (
	"encoding/base64"
	"errors"
	"strings"
	"time"

	"github.com/google/uuid"
)

// ErrBadCursor means that a cursor was not produced by Cursor.String.
var ErrBadCursor = errors.New("invalid cursor")

// Cursor is a position in the list of runs. The ID breaks ties between runs
// created at the same instant.
type Cursor struct {
	CreatedAt time.Time
	ID        uuid.UUID
}

// String encodes the cursor. Clients should treat it as opaque.
func (c Cursor) String() string {
	return base64.RawURLEncoding.EncodeToString([]byte(c.CreatedAt.UTC().Format(time.RFC3339Nano) + " " + c.ID.String()))
}

// ParseCursor reverses String.
func ParseCursor(s string) (*Cursor, error) {
	raw, err := base64.RawURLEncoding.DecodeString(s)
	if err != nil {
		return nil, ErrBadCursor
	}
	at, id, _ := strings.Cut(string(raw), " ")
	var c Cursor
	if c.CreatedAt, err = time.Parse(time.RFC3339Nano, at); err != nil {
		return nil, ErrBadCursor
	}
	if c.ID, err = uuid.Parse(id); err != nil {
		return nil, ErrBadCursor
	}
	return &c, nil
}
