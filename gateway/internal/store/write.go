// Package store reads and writes the shared PostgreSQL database. The tables are
// created by the Rails migrations in review/db/migrate.
package store

import (
	"context"
	"fmt"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"

	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/gateway"
)

// Store is safe for concurrent use.
type Store struct {
	pool *pgxpool.Pool
}

// New returns a Store that uses pool. The caller closes the pool.
func New(pool *pgxpool.Pool) *Store { return &Store{pool: pool} }

// CreateRun implements gateway.Recorder.
func (s *Store) CreateRun(ctx context.Context, run gateway.Run) error {
	_, err := s.pool.Exec(ctx,
		`INSERT INTO runs (id, kind, label, question, question_ref) VALUES ($1, $2, $3, $4, $5)`,
		run.ID, run.Kind, run.Label, run.Question, run.QuestionRef)
	return err
}

// SaveCall implements gateway.Recorder. The call and its passages are written
// together or not at all.
func (s *Store) SaveCall(ctx context.Context, call gateway.Call) error {
	return pgx.BeginFunc(ctx, s.pool, func(tx pgx.Tx) error {
		result, final := call.Result, call.Result.GetFinal()
		notes := final.GetNotes()
		if notes == nil {
			notes = map[string]string{} // the column does not accept a JSON null
		}
		_, err := tx.Exec(ctx, `
			INSERT INTO calls (id, run_id, agent_id, framework, framework_version, model, status, error, answer,
				prompt_tokens, completion_tokens, model_calls, queue_ms, first_token_ms, latency_ms, notes, started_at)
			VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17)`,
			call.ID, call.RunID, call.Agent.GetAgentId(), call.Agent.GetFramework(), call.Agent.GetFrameworkVersion(),
			call.Agent.GetModel(), result.GetStatus(), result.GetError(), final.GetText(),
			final.GetPromptTokens(), final.GetCompletionTokens(), final.GetModelCalls(),
			result.GetQueueMs(), result.GetFirstTokenMs(), result.GetLatencyMs(), notes, call.StartedAt)
		if err != nil {
			return fmt.Errorf("insert call: %w", err)
		}
		// COPY sends all the passages in one round trip.
		_, err = tx.CopyFrom(ctx, pgx.Identifier{"passages"},
			[]string{"call_id", "rank", "doc_id", "chunk_id", "score"},
			pgx.CopyFromSlice(len(call.Passages), func(i int) ([]any, error) {
				p := call.Passages[i]
				return []any{call.ID, p.GetRank(), p.GetDocId(), p.GetChunkId(), p.GetScore()}, nil
			}))
		if err != nil {
			return fmt.Errorf("insert passages: %w", err)
		}
		return nil
	})
}
