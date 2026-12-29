package gateway_test

import (
	"context"
	"errors"
	"strings"
	"sync"
	"testing"
	"time"

	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"

	pb "github.com/gedji2024/polyglot-agent-gateway/gateway/gen/agentgwv1"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/agent"
	. "github.com/gedji2024/polyglot-agent-gateway/gateway/internal/agenttest"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/gateway"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/limiter"
)

// memory is a gateway.Recorder that keeps everything.
type memory struct {
	mu    sync.Mutex
	runs  []gateway.Run
	calls []gateway.Call
	err   error
}

func (m *memory) CreateRun(_ context.Context, r gateway.Run) error {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.runs = append(m.runs, r)
	return m.err
}

func (m *memory) SaveCall(ctx context.Context, c gateway.Call) error {
	if ctx.Err() != nil {
		return ctx.Err() // like a database, refuse a cancelled context
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	m.calls = append(m.calls, c)
	return nil
}

func (m *memory) statuses() string {
	var s []string
	for _, c := range m.calls {
		s = append(s, c.Agent.GetAgentId()+":"+c.Result.GetStatus())
	}
	return strings.Join(s, " ")
}

func newService(m *memory, maxTime time.Duration, agents ...*agent.Agent) *gateway.Service {
	return gateway.New(agent.NewRegistry(agents, nil), m, maxTime)
}

func discard(*pb.AskEvent) error { return nil }

func fill(t *testing.T, a *agent.Agent) {
	t.Helper()
	if err := a.Limiter.Acquire(t.Context()); err != nil {
		t.Fatal(err)
	}
}

func TestAskStreamsAndRecords(t *testing.T) {
	w := &Worker{ID: "a", Script: Say(nil, Retrieved("d1", "d2"), Delta("Hel"), Delta("lo"), Final("Hello"))}
	m := &memory{}
	var kinds []string
	err := newService(m, time.Minute, w.Start(t, 1, 0)).Ask(t.Context(),
		&pb.AskRequest{Question: "q?", AgentId: "a", RunLabel: "test", QuestionRef: "Q1"},
		func(e *pb.AskEvent) error {
			switch e.GetEvent().(type) {
			case *pb.AskEvent_Started:
				kinds = append(kinds, "started")
			case *pb.AskEvent_Retrieved:
				kinds = append(kinds, "retrieved")
			case *pb.AskEvent_Delta:
				kinds = append(kinds, "delta")
			case *pb.AskEvent_Result:
				kinds = append(kinds, "result")
			}
			return nil
		})
	if err != nil {
		t.Fatal(err)
	}
	if got, want := strings.Join(kinds, " "), "started retrieved delta delta result"; got != want {
		t.Errorf("events = %q, want %q", got, want)
	}
	if len(m.runs) != 1 || m.runs[0].Label != "test" || m.runs[0].QuestionRef != "Q1" || m.runs[0].Kind != "ask" {
		t.Errorf("runs = %+v", m.runs)
	}
	if len(m.calls) != 1 {
		t.Fatalf("%d calls recorded, want 1", len(m.calls))
	}
	c := m.calls[0]
	if c.RunID != m.runs[0].ID || len(c.Passages) != 2 || c.Result.GetStatus() != "OK" || c.Result.GetFinal().GetText() != "Hello" {
		t.Errorf("call = %+v", c)
	}
}

func TestAskErrors(t *testing.T) {
	unavailable := status.Error(codes.Unavailable, "down")
	tests := []struct {
		name     string
		script   func(*pb.AnswerRequest, Stream) error
		question string
		agent    string
		wantIs   error      // checked with errors.Is when set
		wantCode codes.Code // otherwise, the gRPC code
		recorded string
	}{
		{name: "empty question", question: " ", wantIs: gateway.ErrInvalid},
		{name: "question too long", question: strings.Repeat("é", 2001), wantIs: gateway.ErrInvalid},
		{name: "invalid UTF-8", question: "\xff", wantIs: gateway.ErrInvalid},
		{name: "unknown agent", question: "q", agent: "zzz", wantIs: gateway.ErrUnknownAgent},
		{name: "worker error", question: "q", agent: "a", script: Say(status.Error(codes.InvalidArgument, "no")),
			wantCode: codes.InvalidArgument, recorded: "a:InvalidArgument"},
		{name: "worker down", question: "q", agent: "a", script: Say(unavailable), wantCode: codes.Unavailable, recorded: "a:Unavailable"},
		{name: "stream without a final event", question: "q", agent: "a", script: Say(nil, Delta("x")),
			wantCode: codes.Internal, recorded: "a:Internal"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			m := &memory{}
			w := &Worker{ID: "a", Script: tt.script}
			err := newService(m, time.Minute, w.Start(t, 1, 0)).Ask(t.Context(),
				&pb.AskRequest{Question: tt.question, AgentId: tt.agent}, discard)
			if tt.wantIs != nil && !errors.Is(err, tt.wantIs) {
				t.Errorf("error = %v, want %v", err, tt.wantIs)
			}
			if tt.wantIs == nil && status.Code(err) != tt.wantCode {
				t.Errorf("error = %v, want code %v", err, tt.wantCode)
			}
			if got := m.statuses(); got != tt.recorded {
				t.Errorf("recorded %q, want %q", got, tt.recorded)
			}
		})
	}
}

func TestAskFallback(t *testing.T) {
	down := status.Error(codes.Unavailable, "down")
	tests := []struct {
		name     string
		first    func(*pb.AnswerRequest, Stream) error
		busy     bool
		wantErr  bool
		recorded string
	}{
		{name: "first agent is down", first: Say(down), recorded: "a:Unavailable b:OK"},
		{name: "first agent is full", busy: true, recorded: "b:OK"},
		{name: "not after content was sent", first: Say(down, Delta("x")), wantErr: true, recorded: "a:Unavailable"},
		{name: "not for other errors", first: Say(status.Error(codes.Internal, "bug")), wantErr: true, recorded: "a:Internal"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			a := (&Worker{ID: "a", Script: tt.first}).Start(t, 1, 0)
			b := (&Worker{ID: "b", Script: Say(nil, Final("ok"))}).Start(t, 2, 0)
			if tt.busy { // equal load keeps a first in the list
				fill(t, a)
				fill(t, b)
			}
			m := &memory{}
			err := newService(m, time.Minute, a, b).Ask(t.Context(), &pb.AskRequest{Question: "q"}, discard)
			if (err != nil) != tt.wantErr {
				t.Errorf("error = %v, want an error: %v", err, tt.wantErr)
			}
			if got := m.statuses(); got != tt.recorded {
				t.Errorf("recorded %q, want %q", got, tt.recorded)
			}
			if len(m.runs) != 1 {
				t.Errorf("%d runs, want 1 for all attempts", len(m.runs))
			}
		})
	}
}

func TestAskOverloadedWritesNothing(t *testing.T) {
	w := &Worker{ID: "a", Script: Block}
	a := w.Start(t, 1, 0)
	fill(t, a)
	m := &memory{}
	err := newService(m, time.Minute, a).Ask(t.Context(), &pb.AskRequest{Question: "q", AgentId: "a"}, discard)
	if !errors.Is(err, limiter.ErrOverloaded) {
		t.Errorf("error = %v, want ErrOverloaded", err)
	}
	if len(m.runs)+len(m.calls)+int(w.Calls.Load()) != 0 {
		t.Error("a refused request reached the database or the worker")
	}
}

func TestInterruptedCallIsRecorded(t *testing.T) {
	tests := []struct {
		name    string
		maxTime time.Duration
		cancel  bool
		want    string
	}{
		{name: "client cancels", maxTime: time.Minute, cancel: true, want: "a:Canceled"},
		{name: "deadline passes", maxTime: 100 * time.Millisecond, want: "a:DeadlineExceeded"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			w := &Worker{ID: "a", Script: func(r *pb.AnswerRequest, s Stream) error {
				if err := s.Send(Delta("partial")); err != nil {
					return err
				}
				return Block(r, s)
			}}
			a := w.Start(t, 1, 0)
			m := &memory{}
			ctx, cancel := context.WithCancel(t.Context())
			defer cancel()
			err := newService(m, tt.maxTime, a).Ask(ctx, &pb.AskRequest{Question: "q", AgentId: "a"}, func(e *pb.AskEvent) error {
				if e.GetDelta() != nil && tt.cancel {
					cancel()
				}
				return nil
			})
			if err == nil {
				t.Error("error = nil")
			}
			if got := m.statuses(); got != tt.want {
				t.Fatalf("recorded %q, want %q", got, tt.want)
			}
			if got := m.calls[0].Result.GetFinal().GetText(); got != "partial" {
				t.Errorf("recorded text %q, want the part received", got)
			}
			if a.Limiter.Load() != 0 {
				t.Error("the slot was not released")
			}
		})
	}
}

func TestCompareIsolatesFailures(t *testing.T) {
	good := (&Worker{ID: "good", Script: Say(nil, Delta("x"), Final("x"))}).Start(t, 1, 0)
	bad := (&Worker{ID: "bad", Script: Say(status.Error(codes.Internal, "bug"))}).Start(t, 1, 0)
	full := (&Worker{ID: "full", Script: Block}).Start(t, 1, 0)
	fill(t, full)

	m := &memory{}
	got := map[string]string{}
	err := newService(m, time.Minute, good, bad, full).Compare(t.Context(), &pb.CompareRequest{Question: "q"},
		func(e *pb.AskEvent) error { // no lock here: -race checks that sends are serialized
			if r := e.GetResult(); r != nil {
				got[e.GetAgentId()] = r.GetStatus()
			}
			return nil
		})
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]string{"good": "OK", "bad": "Internal", "full": "ResourceExhausted"}
	for id, code := range want {
		if got[id] != code {
			t.Errorf("%s: status %q, want %q", id, got[id], code)
		}
	}
	if len(m.runs) != 1 || len(m.calls) != 2 {
		t.Errorf("%d runs and %d calls recorded, want 1 and 2", len(m.runs), len(m.calls))
	}
}

func TestCompareStopsWhenTheClientIsGone(t *testing.T) {
	a := (&Worker{ID: "a", Script: Say(nil, Delta("x"), Final("x"))}).Start(t, 1, 0)
	b := (&Worker{ID: "b", Script: Block}).Start(t, 1, 0)
	gone := errors.New("client gone")
	err := newService(&memory{}, time.Minute, a, b).Compare(t.Context(), &pb.CompareRequest{Question: "q"},
		func(e *pb.AskEvent) error {
			if e.GetDelta() != nil {
				return gone
			}
			return nil
		})
	if !errors.Is(err, gone) { // and it returned, although b never ends by itself
		t.Errorf("error = %v, want %v", err, gone)
	}
}

func TestCompareRejectsBadLists(t *testing.T) {
	a := (&Worker{ID: "a"}).Start(t, 1, 0)
	s := newService(&memory{}, time.Minute, a)
	if err := s.Compare(t.Context(), &pb.CompareRequest{Question: "q", AgentIds: []string{"a", "a"}}, discard); !errors.Is(err, gateway.ErrInvalid) {
		t.Errorf("duplicate agent: error = %v", err)
	}
	if err := s.Compare(t.Context(), &pb.CompareRequest{Question: "q", AgentIds: []string{"x"}}, discard); !errors.Is(err, gateway.ErrUnknownAgent) {
		t.Errorf("unknown agent: error = %v", err)
	}
	if err := newService(&memory{}, time.Minute).Compare(t.Context(), &pb.CompareRequest{Question: "q"}, discard); !errors.Is(err, gateway.ErrNoAgent) {
		t.Errorf("no agent: error = %v", err)
	}
}

func TestRunNotCreatedReleasesTheSlot(t *testing.T) {
	a := (&Worker{ID: "a", Script: Say(nil, Final("x"))}).Start(t, 1, 0)
	err := newService(&memory{err: errors.New("disk full")}, time.Minute, a).Ask(t.Context(), &pb.AskRequest{Question: "q"}, discard)
	if err == nil || a.Limiter.Load() != 0 {
		t.Errorf("error = %v, load = %d", err, a.Limiter.Load())
	}
}

// BenchmarkAsk measures what the gateway adds around a worker that answers at
// once: two gRPC hops are in memory and nothing is written to a database.
func BenchmarkAsk(b *testing.B) {
	a := (&Worker{ID: "a", Script: Say(nil, Delta("x"), Final("x"))}).Start(b, 64, 1024)
	s := newService(&memory{}, time.Minute, a)
	req := &pb.AskRequest{Question: "q", AgentId: "a"}
	b.ReportAllocs()
	b.RunParallel(func(p *testing.PB) {
		for p.Next() {
			if err := s.Ask(b.Context(), req, discard); err != nil {
				b.Error(err)
				return
			}
		}
	})
}
