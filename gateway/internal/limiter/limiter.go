// Package limiter bounds how many calls run at once and how many may wait.
package limiter

import (
	"context"
	"errors"
	"sync/atomic"
)

// ErrOverloaded means that every slot is busy and the waiting line is full.
var ErrOverloaded = errors.New("overloaded")

// Limiter admits up to a fixed number of holders. Beyond that, a bounded number
// of callers wait; the rest are refused at once. Refusing early keeps latency
// predictable under overload: work that cannot start soon is never queued.
type Limiter struct {
	slots    chan struct{}
	maxQueue int64
	waiting  atomic.Int64
}

// New returns a Limiter with the given number of slots and waiting places.
func New(slots, queue int) *Limiter {
	return &Limiter{slots: make(chan struct{}, slots), maxQueue: int64(queue)}
}

// Acquire takes a slot, waiting for one if the line has room. The caller must
// call Release exactly once when err is nil. It returns ErrOverloaded without
// waiting when the line is full, or ctx.Err() when ctx ends first.
func (l *Limiter) Acquire(ctx context.Context) error {
	select {
	case l.slots <- struct{}{}:
		return nil
	default:
	}

	if l.waiting.Add(1) > l.maxQueue {
		l.waiting.Add(-1)
		return ErrOverloaded
	}
	defer l.waiting.Add(-1)

	select {
	case l.slots <- struct{}{}:
		return nil
	case <-ctx.Done():
		return ctx.Err()
	}
}

// Release gives a slot back.
func (l *Limiter) Release() { <-l.slots }

// Load is the number of calls running or waiting.
func (l *Limiter) Load() int { return len(l.slots) + int(l.waiting.Load()) }
