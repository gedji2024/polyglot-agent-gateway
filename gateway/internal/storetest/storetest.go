// Package storetest gives each test its own database, built from the schema that
// the Rails migrations produce.
package storetest

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"testing"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"

	pb "github.com/gedji2024/polyglot-agent-gateway/gateway/gen/agentgwv1"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/gateway"
)

// psqlCommand matches lines such as \restrict, which only psql understands.
var psqlCommand = regexp.MustCompile(`(?m)^\\.*$`)

// Pool returns a pool on a new database. The test is skipped when
// AGW_TEST_DATABASE_URL is not set. Its role needs the CREATEDB right.
func Pool(t testing.TB) *pgxpool.Pool {
	t.Helper()
	url := os.Getenv("AGW_TEST_DATABASE_URL")
	if url == "" {
		t.Skip("AGW_TEST_DATABASE_URL is not set")
	}
	ctx := context.Background()
	admin, err := pgx.Connect(ctx, url)
	if err != nil {
		t.Fatal(err)
	}
	name := "agw_go_" + uuid.NewString()[:8]
	if _, err := admin.Exec(ctx, `CREATE DATABASE "`+name+`"`); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if _, err := admin.Exec(ctx, `DROP DATABASE "`+name+`"`); err != nil {
			t.Error(err)
		}
		admin.Close(ctx)
	})

	cfg, err := pgxpool.ParseConfig(url)
	if err != nil {
		t.Fatal(err)
	}
	cfg.ConnConfig.Database = name
	pool, err := pgxpool.NewWithConfig(ctx, cfg)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(pool.Close)
	loadSchema(t, pool)
	return pool
}

func loadSchema(t testing.TB, pool *pgxpool.Pool) {
	t.Helper()
	_, here, _, _ := runtime.Caller(0)
	schema, err := os.ReadFile(filepath.Join(filepath.Dir(here), "../../../review/db/structure.sql"))
	if err != nil {
		t.Fatal(err)
	}
	conn, err := pool.Acquire(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Release()
	// The simple protocol of PgConn accepts several statements at once.
	if _, err := conn.Conn().PgConn().Exec(context.Background(), psqlCommand.ReplaceAllString(string(schema), "")).ReadAll(); err != nil {
		t.Fatalf("load schema: %v", err)
	}
}

// NewRun and NewCall return valid records for tests.
func NewRun(label, ref string) gateway.Run {
	return gateway.Run{ID: uuid.New(), Kind: "compare", Label: label, Question: "Question " + ref, QuestionRef: ref}
}

func NewCall(run gateway.Run, agentID string, passages int) gateway.Call {
	c := gateway.Call{
		ID: uuid.New(), RunID: run.ID, StartedAt: time.Now(),
		Agent: &pb.AgentInfo{AgentId: agentID, Framework: "scripted", FrameworkVersion: "1", Model: "none"},
		Result: &pb.CallResult{Status: "OK", LatencyMs: 100, FirstTokenMs: 40, Final: &pb.Final{
			Text: "answer", PromptTokens: 10, CompletionTokens: 5, ModelCalls: 1, Notes: map[string]string{"queries": "deadline"},
		}},
	}
	for i := range passages {
		doc := fmt.Sprintf("doc%d", i+1)
		c.Passages = append(c.Passages, &pb.Passage{DocId: doc, ChunkId: doc + "#0", Rank: int32(i + 1), Score: 0.5})
	}
	return c
}
