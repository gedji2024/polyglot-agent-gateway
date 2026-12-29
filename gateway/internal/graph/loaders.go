package graph

import (
	"context"
	"time"

	"github.com/google/uuid"
	"github.com/vikstrous/dataloadgen"

	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/store"
)

// loaders avoid the N+1 problem: resolving `calls` on 50 runs would send 50
// queries. A loader waits a moment, then fetches all the keys it was given in one.
type loaders struct {
	calls    *dataloadgen.Loader[uuid.UUID, []store.Call]
	passages *dataloadgen.Loader[uuid.UUID, []store.Passage]
	verdicts *dataloadgen.Loader[uuid.UUID, []store.Verdict]
}

func newLoaders(s *store.Store) *loaders {
	return &loaders{
		calls:    newLoader(s.CallsByRun),
		passages: newLoader(s.PassagesByCall),
		verdicts: newLoader(s.VerdictsByCall),
	}
}

// newLoader adapts a query that returns a map to what dataloadgen expects: one
// result per key, in the order of the keys. A key without rows gets nil.
func newLoader[T any](fetch func(context.Context, []uuid.UUID) (map[uuid.UUID][]T, error)) *dataloadgen.Loader[uuid.UUID, []T] {
	return dataloadgen.NewLoader(func(ctx context.Context, ids []uuid.UUID) ([][]T, []error) {
		found, err := fetch(ctx, ids)
		if err != nil {
			return nil, []error{err}
		}
		out := make([][]T, len(ids))
		for i, id := range ids {
			out[i] = found[id]
		}
		return out, nil
	}, dataloadgen.WithWait(2*time.Millisecond))
}

type loadersKey struct{}

func loadersFrom(ctx context.Context) *loaders { return ctx.Value(loadersKey{}).(*loaders) }
