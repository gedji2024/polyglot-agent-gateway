package store_test

import (
	"context"
	"errors"
	"testing"
	"time"

	"github.com/google/uuid"

	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/gateway"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/store"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/storetest"
)

var _ gateway.Recorder = (*store.Store)(nil)

func TestCursorRoundTrip(t *testing.T) {
	want := store.Cursor{CreatedAt: time.Date(2026, 1, 2, 3, 4, 5, 678901000, time.UTC), ID: uuid.New()}
	got, err := store.ParseCursor(want.String())
	if err != nil || !got.CreatedAt.Equal(want.CreatedAt) || got.ID != want.ID {
		t.Errorf("ParseCursor(String()) = %v, %v, want %v", got, err, want)
	}
}

func FuzzParseCursor(f *testing.F) {
	f.Add("")
	f.Add("AAAA")
	f.Add(store.Cursor{ID: uuid.New()}.String())
	f.Fuzz(func(t *testing.T, s string) {
		if c, err := store.ParseCursor(s); (c == nil) != errors.Is(err, store.ErrBadCursor) {
			t.Errorf("ParseCursor(%q) = %v, %v", s, c, err)
		}
	})
}

func save(t *testing.T, s *store.Store, run gateway.Run, calls ...gateway.Call) {
	t.Helper()
	if err := s.CreateRun(t.Context(), run); err != nil {
		t.Fatal(err)
	}
	for _, c := range calls {
		if err := s.SaveCall(t.Context(), c); err != nil {
			t.Fatal(err)
		}
	}
}

func TestSaveAndReadBack(t *testing.T) {
	s := store.New(storetest.Pool(t))
	run := storetest.NewRun("dev", "D01")
	call := storetest.NewCall(run, "a", 2)
	bare := storetest.NewCall(run, "b", 0)
	bare.Result.Final.Notes = nil
	save(t, s, run, call, bare)

	got, err := s.Run(t.Context(), run.ID)
	if err != nil || got == nil || got.Question != run.Question {
		t.Fatalf("Run() = %+v, %v", got, err)
	}
	calls, err := s.CallsByRun(t.Context(), []uuid.UUID{run.ID, uuid.New()})
	if err != nil || len(calls[run.ID]) != 2 {
		t.Fatalf("CallsByRun() = %v, %v", calls, err)
	}
	first := calls[run.ID][0]
	if first.ID != call.ID || first.Answer != "answer" || first.Notes["queries"] != "deadline" || first.LatencyMs != 100 {
		t.Errorf("call = %+v", first)
	}
	// PostgreSQL keeps microseconds.
	if d := first.StartedAt.Sub(call.StartedAt).Abs(); d > time.Microsecond {
		t.Errorf("started_at is off by %v: time zone lost?", d)
	}
	passages, err := s.PassagesByCall(t.Context(), []uuid.UUID{call.ID, bare.ID})
	if err != nil || len(passages[call.ID]) != 2 || passages[call.ID][0].Rank != 1 || len(passages[bare.ID]) != 0 {
		t.Errorf("PassagesByCall() = %v, %v", passages, err)
	}
	if missing, err := s.Run(t.Context(), uuid.New()); missing != nil || err != nil {
		t.Errorf("Run(unknown) = %v, %v, want nil, nil", missing, err)
	}
}

func TestSaveCallIsAtomic(t *testing.T) {
	s := store.New(storetest.Pool(t))
	run := storetest.NewRun("dev", "D01")
	call := storetest.NewCall(run, "a", 2)
	call.Passages[1].Rank = 1 // breaks the unique index, after the call was inserted
	if err := s.CreateRun(t.Context(), run); err != nil {
		t.Fatal(err)
	}
	if err := s.SaveCall(t.Context(), call); err == nil {
		t.Fatal("SaveCall() = nil, want an error")
	}
	if calls, err := s.CallsByRun(t.Context(), []uuid.UUID{run.ID}); err != nil || len(calls) != 0 {
		t.Errorf("a half-written call remains: %v, %v", calls, err)
	}
}

func TestRunsPages(t *testing.T) {
	pool := storetest.Pool(t)
	s := store.New(pool)
	for range 5 {
		save(t, s, storetest.NewRun("dev", "D01"))
	}
	save(t, s, storetest.NewRun("other", "D02"))
	// The same instant for all, so that only the ID separates them.
	if _, err := pool.Exec(t.Context(), `UPDATE runs SET created_at = now()`); err != nil {
		t.Fatal(err)
	}

	label := "dev"
	seen := map[uuid.UUID]bool{}
	var cursor *store.Cursor
	pages := 0
	for {
		runs, next, err := s.Runs(t.Context(), store.RunFilter{Label: &label}, 2, cursor)
		if err != nil {
			t.Fatal(err)
		}
		pages++
		for _, r := range runs {
			if seen[r.ID] || r.Label != label {
				t.Errorf("unexpected run %+v", r)
			}
			seen[r.ID] = true
		}
		if pages == 1 { // a run added while paging must not shift the next pages
			save(t, s, storetest.NewRun("dev", "D03"))
		}
		if cursor = next; cursor == nil {
			break
		}
	}
	if len(seen) != 5 || pages != 3 {
		t.Errorf("%d runs in %d pages, want 5 in 3", len(seen), pages)
	}
}

func TestAgentStats(t *testing.T) {
	s := store.New(storetest.Pool(t))
	run := storetest.NewRun("dev", "D01")
	fast, slow, failed := storetest.NewCall(run, "a", 0), storetest.NewCall(run, "a", 0), storetest.NewCall(run, "a", 0)
	slow.Result.LatencyMs = 300
	failed.Result.Status, failed.Result.LatencyMs = "Internal", 9999
	down := storetest.NewCall(run, "b", 0)
	down.Result.Status = "Unavailable"
	save(t, s, run, fast, slow, failed, down)

	label := "dev"
	got, err := s.AgentStats(t.Context(), &label)
	if err != nil || len(got) != 2 {
		t.Fatalf("AgentStats() = %v, %v", got, err)
	}
	if a := got[0]; a.Calls != 3 || a.Succeeded != 2 || *a.P50LatencyMs != 200 {
		t.Errorf("a = %+v, want 3 calls, 2 succeeded, median 200 without the failed call", a)
	}
	if b := got[1]; b.Succeeded != 0 || b.P50LatencyMs != nil {
		t.Errorf("b = %+v, want no median", b)
	}
	labels, err := s.Labels(t.Context())
	if err != nil || len(labels) != 1 || labels[0] != "dev" {
		t.Errorf("Labels() = %v, %v", labels, err)
	}
}

func BenchmarkSaveCall(b *testing.B) {
	s := store.New(storetest.Pool(b))
	run := storetest.NewRun("bench", "")
	if err := s.CreateRun(context.Background(), run); err != nil {
		b.Fatal(err)
	}
	b.ReportAllocs()
	for b.Loop() {
		if err := s.SaveCall(context.Background(), storetest.NewCall(run, "a", 4)); err != nil {
			b.Fatal(err)
		}
	}
}
