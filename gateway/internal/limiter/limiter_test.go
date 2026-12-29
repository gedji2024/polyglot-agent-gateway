package limiter

import (
	"context"
	"errors"
	"sync"
	"sync/atomic"
	"testing"
	"testing/synctest"
	"time"
)

func TestAcquire(t *testing.T) {
	tests := []struct {
		name         string
		slots, queue int
		callers      int
		wantRefused  int
	}{
		{name: "room for all", slots: 3, queue: 0, callers: 3, wantRefused: 0},
		{name: "extra callers wait", slots: 1, queue: 2, callers: 3, wantRefused: 0},
		{name: "full line refuses", slots: 1, queue: 1, callers: 5, wantRefused: 3},
		{name: "no line at all", slots: 2, queue: 0, callers: 5, wantRefused: 3},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			// synctest gives the test a fake clock: the sleep takes no real time and
			// all callers have settled before the first slot is released.
			synctest.Test(t, func(t *testing.T) {
				l := New(tt.slots, tt.queue)
				var refused atomic.Int64
				var wg sync.WaitGroup
				for range tt.callers {
					wg.Go(func() {
						if err := l.Acquire(t.Context()); err != nil {
							if !errors.Is(err, ErrOverloaded) {
								t.Errorf("Acquire() = %v, want ErrOverloaded", err)
							}
							refused.Add(1)
							return
						}
						defer l.Release()
						time.Sleep(time.Second)
					})
				}
				wg.Wait()
				if got := int(refused.Load()); got != tt.wantRefused {
					t.Errorf("refused = %d, want %d", got, tt.wantRefused)
				}
				if got := l.Load(); got != 0 {
					t.Errorf("Load() after all callers left = %d, want 0", got)
				}
			})
		})
	}
}

func TestAcquireStopsWaitingWithContext(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		l := New(1, 1)
		if err := l.Acquire(t.Context()); err != nil {
			t.Fatal(err)
		}
		ctx, cancel := context.WithTimeout(t.Context(), time.Minute)
		defer cancel()

		if err := l.Acquire(ctx); !errors.Is(err, context.DeadlineExceeded) {
			t.Fatalf("Acquire() = %v, want DeadlineExceeded", err)
		}
		if got := l.Load(); got != 1 {
			t.Errorf("Load() = %d, want 1: the caller that gave up must leave the line", got)
		}
	})
}

func TestNeverExceedsSlots(t *testing.T) {
	const slots = 4
	l := New(slots, 1000)
	var running, peak atomic.Int64
	var wg sync.WaitGroup
	for range 500 {
		wg.Go(func() {
			if err := l.Acquire(t.Context()); err != nil {
				t.Errorf("Acquire() = %v", err)
				return
			}
			defer l.Release()
			n := running.Add(1)
			for p := peak.Load(); n > p && !peak.CompareAndSwap(p, n); p = peak.Load() {
			}
			running.Add(-1)
		})
	}
	wg.Wait()
	if got := peak.Load(); got > slots {
		t.Errorf("peak concurrency = %d, want at most %d", got, slots)
	}
}

func BenchmarkAcquireRelease(b *testing.B) {
	l := New(64, 1024)
	b.ReportAllocs()
	b.RunParallel(func(pb *testing.PB) {
		for pb.Next() {
			if err := l.Acquire(b.Context()); err == nil {
				l.Release()
			}
		}
	})
}
