package graph

import (
	"context"
	"errors"
	"log/slog"
	"net/http"

	"github.com/99designs/gqlgen/graphql"
	"github.com/99designs/gqlgen/graphql/handler"
	"github.com/99designs/gqlgen/graphql/handler/extension"
	"github.com/99designs/gqlgen/graphql/handler/transport"
	"github.com/vektah/gqlparser/v2/gqlerror"

	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/store"
)

const (
	maxPageSize = 100
	// maxComplexity allows a full page of runs with their calls and passages,
	// but not one that also nests everything else.
	maxComplexity = 25_000
	// Assumed list sizes, used to price nested fields before running a query.
	callsPerRun     = 8
	passagesPerCall = 4
	verdictsPerCall = 2
	maxBodyBytes    = 1 << 20
)

// NewHandler returns the HTTP handler of the GraphQL API.
func NewHandler(s *store.Store) http.Handler {
	cfg := Config{Resolvers: &Resolver{Store: s}}
	cfg.Complexity.Query.Runs = func(child int, _ *store.RunFilter, first int, _ *string) int {
		return 1 + max(first, 1)*child
	}
	cfg.Complexity.Run.Calls = func(child int) int { return 1 + callsPerRun*child }
	cfg.Complexity.Call.Passages = func(child int) int { return 1 + passagesPerCall*child }
	cfg.Complexity.Call.Verdicts = func(child int) int { return 1 + verdictsPerCall*child }

	srv := handler.New(NewExecutableSchema(cfg))
	srv.AddTransport(transport.POST{})
	srv.Use(extension.Introspection{})
	srv.Use(extension.FixedComplexityLimit(maxComplexity))
	srv.SetErrorPresenter(presentError)

	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		r.Body = http.MaxBytesReader(w, r.Body, maxBodyBytes)
		// New loaders for each request: they cache, and must not outlive it.
		ctx := context.WithValue(r.Context(), loadersKey{}, newLoaders(s))
		srv.ServeHTTP(w, r.WithContext(ctx))
	})
}

// presentError keeps errors from the database in the log, away from clients.
func presentError(ctx context.Context, err error) *gqlerror.Error {
	out := graphql.DefaultErrorPresenter(ctx, err)
	var known *gqlerror.Error
	if errors.As(err, &known) && known.Err == nil || errors.Is(err, store.ErrBadCursor) || errors.Is(err, errPageSize) {
		return out
	}
	slog.ErrorContext(ctx, "graphql", "path", out.Path.String(), "error", err)
	out.Message = "internal error"
	return out
}
