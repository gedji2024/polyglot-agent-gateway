package store

import (
	"context"
	"errors"
	"fmt"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5"
)

// Run is a stored run.
type Run struct {
	ID          uuid.UUID
	Kind        string
	Label       string
	Question    string
	QuestionRef string
	CreatedAt   time.Time
}

// Call is a stored call.
type Call struct {
	ID               uuid.UUID
	RunID            uuid.UUID
	AgentID          string
	Framework        string
	FrameworkVersion string
	Model            string
	Status           string
	Error            string
	Answer           string
	PromptTokens     int
	CompletionTokens int
	ModelCalls       int
	QueueMs          int
	FirstTokenMs     int
	LatencyMs        int
	Notes            map[string]any
	StartedAt        time.Time
}

// Passage is a passage that a call retrieved.
type Passage struct {
	CallID  uuid.UUID
	Rank    int
	DocID   string
	ChunkID string
	Score   float64
}

// Verdict is a person's opinion of a call.
type Verdict struct {
	CallID    uuid.UUID
	Reviewer  string
	Rating    string
	Comment   string
	UpdatedAt time.Time
}

// AgentStats sums up the calls of one agent.
type AgentStats struct {
	AgentID          string
	Calls            int
	Succeeded        int
	P50LatencyMs     *float64
	P95LatencyMs     *float64
	PromptTokens     int
	CompletionTokens int
}

// RunFilter narrows Runs. Nil fields match everything.
type RunFilter struct {
	Label       *string
	QuestionRef *string
}

// Runs returns up to limit runs, newest first, starting after the cursor. A nil
// cursor means the beginning. next is nil on the last page.
//
// Pages are found by comparing keys, not with OFFSET: a run added while someone
// is paging does not shift the rows, and the index is used at any depth.
func (s *Store) Runs(ctx context.Context, filter RunFilter, limit int, after *Cursor) (runs []Run, next *Cursor, err error) {
	var afterTime *time.Time
	var afterID *uuid.UUID
	if after != nil {
		afterTime, afterID = &after.CreatedAt, &after.ID
	}
	// One row more than asked tells whether another page exists.
	runs, err = query[Run](ctx, s, `
		SELECT id, kind, label, question, question_ref, created_at
		FROM runs
		WHERE ($1::text IS NULL OR label = $1)
		  AND ($2::text IS NULL OR question_ref = $2)
		  AND ($3::timestamptz IS NULL OR (created_at, id) < ($3, $4::uuid))
		ORDER BY created_at DESC, id DESC
		LIMIT $5`, filter.Label, filter.QuestionRef, afterTime, afterID, limit+1)
	if err != nil {
		return nil, nil, fmt.Errorf("list runs: %w", err)
	}
	if len(runs) > limit {
		runs = runs[:limit]
		last := runs[limit-1]
		next = &Cursor{CreatedAt: last.CreatedAt, ID: last.ID}
	}
	return runs, next, nil
}

// Run returns one run, or nil when the ID is unknown.
func (s *Store) Run(ctx context.Context, id uuid.UUID) (*Run, error) {
	rows, _ := s.pool.Query(ctx, `
		SELECT id, kind, label, question, question_ref, created_at FROM runs WHERE id = $1`, id)
	run, err := pgx.CollectExactlyOneRow(rows, pgx.RowToAddrOfStructByPos[Run])
	if errors.Is(err, pgx.ErrNoRows) {
		return nil, nil
	}
	return run, err
}

// CallsByRun returns the calls of several runs.
func (s *Store) CallsByRun(ctx context.Context, runIDs []uuid.UUID) (map[uuid.UUID][]Call, error) {
	calls, err := query[Call](ctx, s, `
		SELECT id, run_id, agent_id, framework, framework_version, model, status, error, answer,
			prompt_tokens, completion_tokens, model_calls, queue_ms, first_token_ms, latency_ms, notes, started_at
		FROM calls WHERE run_id = ANY($1) ORDER BY started_at, agent_id`, runIDs)
	return groupBy(calls, func(c Call) uuid.UUID { return c.RunID }), err
}

// PassagesByCall returns the passages of several calls, best rank first.
func (s *Store) PassagesByCall(ctx context.Context, callIDs []uuid.UUID) (map[uuid.UUID][]Passage, error) {
	passages, err := query[Passage](ctx, s, `
		SELECT call_id, rank, doc_id, chunk_id, score
		FROM passages WHERE call_id = ANY($1) ORDER BY call_id, rank`, callIDs)
	return groupBy(passages, func(p Passage) uuid.UUID { return p.CallID }), err
}

// VerdictsByCall returns the verdicts on several calls.
func (s *Store) VerdictsByCall(ctx context.Context, callIDs []uuid.UUID) (map[uuid.UUID][]Verdict, error) {
	verdicts, err := query[Verdict](ctx, s, `
		SELECT call_id, reviewer, rating, comment, updated_at
		FROM verdicts WHERE call_id = ANY($1) ORDER BY reviewer`, callIDs)
	return groupBy(verdicts, func(v Verdict) uuid.UUID { return v.CallID }), err
}

// AgentStats sums up calls by agent, over one label or, when it is nil, over all.
func (s *Store) AgentStats(ctx context.Context, label *string) ([]AgentStats, error) {
	return query[AgentStats](ctx, s, `
		SELECT agent_id,
			count(*),
			count(*) FILTER (WHERE status = 'OK'),
			percentile_cont(0.50) WITHIN GROUP (ORDER BY latency_ms) FILTER (WHERE status = 'OK'),
			percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) FILTER (WHERE status = 'OK'),
			sum(prompt_tokens),
			sum(completion_tokens)
		FROM calls JOIN runs ON runs.id = calls.run_id
		WHERE $1::text IS NULL OR label = $1
		GROUP BY agent_id ORDER BY agent_id`, label)
}

// Labels returns every label in use.
func (s *Store) Labels(ctx context.Context) ([]string, error) {
	rows, _ := s.pool.Query(ctx, `SELECT DISTINCT label FROM runs WHERE label <> '' ORDER BY label`)
	return pgx.CollectRows(rows, pgx.RowTo[string])
}

// query runs sql and reads each row into a T, columns in the order of its fields.
// An error from Query is also reported by CollectRows, so it is checked once.
func query[T any](ctx context.Context, s *Store, sql string, args ...any) ([]T, error) {
	rows, _ := s.pool.Query(ctx, sql, args...)
	return pgx.CollectRows(rows, pgx.RowToStructByPos[T])
}

func groupBy[K comparable, T any](items []T, key func(T) K) map[K][]T {
	groups := make(map[K][]T)
	for _, item := range items {
		groups[key(item)] = append(groups[key(item)], item)
	}
	return groups
}
