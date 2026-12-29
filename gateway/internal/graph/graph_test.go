package graph_test

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"

	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/graph"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/store"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/storetest"
)

// queryCounter counts the queries that reach the database.
type queryCounter struct{ n atomic.Int32 }

func (c *queryCounter) TraceQueryStart(ctx context.Context, _ *pgx.Conn, _ pgx.TraceQueryStartData) context.Context {
	c.n.Add(1)
	return ctx
}
func (c *queryCounter) TraceQueryEnd(context.Context, *pgx.Conn, pgx.TraceQueryEndData) {}

// fixture stores runs runs of two calls with three passages each.
func fixture(t *testing.T, runs int) (http.Handler, *queryCounter, *pgxpool.Pool) {
	t.Helper()
	pool := storetest.Pool(t)
	s := store.New(pool)
	for i := range runs {
		run := storetest.NewRun("dev", fmt.Sprintf("D%02d", i))
		if err := s.CreateRun(t.Context(), run); err != nil {
			t.Fatal(err)
		}
		for _, id := range []string{"a", "b"} {
			if err := s.SaveCall(t.Context(), storetest.NewCall(run, id, 3)); err != nil {
				t.Fatal(err)
			}
		}
	}
	counter := &queryCounter{}
	cfg := pool.Config()
	cfg.ConnConfig.Tracer = counter
	counted, err := pgxpool.NewWithConfig(t.Context(), cfg)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(counted.Close)
	return graph.NewHandler(store.New(counted)), counter, pool
}

// do runs a GraphQL query and returns the data and the first error message.
func do(t *testing.T, h http.Handler, query string, out any) string {
	t.Helper()
	body, _ := json.Marshal(map[string]string{"query": query})
	req := httptest.NewRequest(http.MethodPost, "/graphql", strings.NewReader(string(body)))
	req.Header.Set("Content-Type", "application/json")
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	var resp struct {
		Data   json.RawMessage
		Errors []struct{ Message string }
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &resp); err != nil {
		t.Fatalf("response %q: %v", rec.Body, err)
	}
	if len(resp.Errors) > 0 {
		return resp.Errors[0].Message
	}
	if out != nil {
		if err := json.Unmarshal(resp.Data, out); err != nil {
			t.Fatal(err)
		}
	}
	return ""
}

func TestNestedQueryUsesOneQueryPerLevel(t *testing.T) {
	h, counter, _ := fixture(t, 10)
	var got struct {
		Runs struct {
			Items []struct {
				Calls []struct {
					AgentID  string
					Passages []struct{ DocID string }
				}
			}
		}
	}
	const q = `{ runs(first: 10) { items { calls { agentId passages { docId } } } } }`
	if msg := do(t, h, q, &got); msg != "" {
		t.Fatal(msg)
	}
	if len(got.Runs.Items) != 10 || len(got.Runs.Items[0].Calls) != 2 || len(got.Runs.Items[0].Calls[0].Passages) != 3 {
		t.Fatalf("unexpected data: %+v", got)
	}
	// Without loaders: 1 + 10 + 20 = 31. The limit leaves room for a batch
	// split in two when the machine is slow.
	if n := counter.n.Load(); n < 3 || n > 6 {
		t.Errorf("%d database queries, want about 3", n)
	}
}

func TestPaging(t *testing.T) {
	h, _, _ := fixture(t, 3)
	type page struct {
		Runs struct {
			Items      []struct{ QuestionRef string }
			NextCursor *string
		}
	}
	var first, second page
	do(t, h, `{ runs(first: 2) { items { questionRef } nextCursor } }`, &first)
	if len(first.Runs.Items) != 2 || first.Runs.Items[0].QuestionRef != "D02" || first.Runs.NextCursor == nil {
		t.Fatalf("first page = %+v", first)
	}
	do(t, h, fmt.Sprintf(`{ runs(first: 2, after: %q) { items { questionRef } nextCursor } }`, *first.Runs.NextCursor), &second)
	if len(second.Runs.Items) != 1 || second.Runs.Items[0].QuestionRef != "D00" || second.Runs.NextCursor != nil {
		t.Errorf("second page = %+v", second)
	}
}

func TestErrors(t *testing.T) {
	h, _, pool := fixture(t, 0)
	tests := []struct{ name, query, want string }{
		{"page size", `{ runs(first: 0) { nextCursor } }`, "first must be between 1 and 100"},
		{"cursor", `{ runs(after: "zzz") { nextCursor } }`, "invalid cursor"},
		{"too complex", `{ runs(first: 100) { items { calls { answer passages { rank docId chunkId score }
			verdicts { rating reviewer comment updatedAt } model status latencyMs promptTokens completionTokens
			agentId error framework frameworkVersion notes queueMs startedAt } } } }`, "exceeds the limit"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			if got := do(t, h, tt.query, nil); !strings.Contains(got, tt.want) {
				t.Errorf("error = %q, want it to contain %q", got, tt.want)
			}
		})
	}
	t.Run("database details stay private", func(t *testing.T) {
		if _, err := pool.Exec(t.Context(), `DROP TABLE runs CASCADE`); err != nil {
			t.Fatal(err)
		}
		if got := do(t, h, `{ labels }`, nil); got != "internal error" {
			t.Errorf("error = %q", got)
		}
	})
}

func TestStatsAndSingleRun(t *testing.T) {
	h, _, _ := fixture(t, 1)
	var got struct {
		Labels     []string
		AgentStats []struct {
			AgentID      string
			Calls        int
			P50LatencyMs float64
		}
	}
	if msg := do(t, h, `{ labels agentStats(label: "dev") { agentId calls p50LatencyMs } }`, &got); msg != "" {
		t.Fatal(msg)
	}
	if len(got.Labels) != 1 || len(got.AgentStats) != 2 || got.AgentStats[0].P50LatencyMs != 100 {
		t.Errorf("got %+v", got)
	}
	var missing struct{ Run *struct{ Kind string } }
	if msg := do(t, h, `{ run(id: "00000000-0000-0000-0000-000000000001") { kind } }`, &missing); msg != "" || missing.Run != nil {
		t.Errorf("unknown run: %+v, %q", missing, msg)
	}
}
