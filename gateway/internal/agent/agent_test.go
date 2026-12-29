package agent_test

import (
	"context"
	"testing"
	"testing/synctest"
	"time"

	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"

	pb "github.com/gedji2024/polyglot-agent-gateway/gateway/gen/agentgwv1"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/agent"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/agenttest"
)

func ids(agents []*agent.Agent) string {
	s := ""
	for _, a := range agents {
		s += a.ID
	}
	return s
}

func TestCandidates(t *testing.T) {
	tests := []struct {
		name string
		auto []string
		load map[string]int // calls already running
		want string
	}{
		{name: "ties keep the configured order", want: "abc"},
		{name: "least loaded first", load: map[string]int{"a": 2, "b": 1}, want: "cba"},
		{name: "only the agents allowed", auto: []string{"c", "b"}, want: "bc"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			var agents []*agent.Agent
			for _, id := range []string{"a", "b", "c"} {
				a := (&agenttest.Worker{ID: id}).Start(t, 4, 0)
				for range tt.load[id] {
					if err := a.Limiter.Acquire(t.Context()); err != nil {
						t.Fatal(err)
					}
				}
				agents = append(agents, a)
			}
			if got := ids(agent.NewRegistry(agents, tt.auto).Candidates()); got != tt.want {
				t.Errorf("Candidates() = %q, want %q", got, tt.want)
			}
		})
	}
}

func TestProbe(t *testing.T) {
	server := grpc.NewServer()
	pb.RegisterAgentWorkerServer(server, &agenttest.Worker{ID: "b"})
	conn := agenttest.Dial(t, server)

	t.Run("a worker with another name is refused", func(t *testing.T) {
		a := agent.New("a", conn, 1, 0)
		if err := a.Probe(t.Context()); err == nil {
			t.Error("Probe() = nil, want an error")
		}
		if _, ok := a.Info(); ok {
			t.Error("the agent is available")
		}
	})
	t.Run("an agent becomes unavailable when its worker stops", func(t *testing.T) {
		b := agent.New("b", conn, 1, 0)
		if err := b.Probe(t.Context()); err != nil {
			t.Fatal(err)
		}
		if got := agent.NewRegistry([]*agent.Agent{b}, nil).Available(); len(got) != 1 {
			t.Fatalf("Available() has %d agents, want 1", len(got))
		}
		server.Stop()
		if err := b.Probe(t.Context()); err == nil {
			t.Error("Probe() = nil after the worker stopped")
		}
		if _, ok := b.Info(); ok {
			t.Error("the agent is still available")
		}
	})
}

func TestAnswerEndsOnFirstError(t *testing.T) {
	broken := status.Error(codes.Internal, "broken")
	w := &agenttest.Worker{ID: "a", Script: agenttest.Say(broken, agenttest.Delta("x"))}
	a := w.Start(t, 1, 0)
	var events, errs int
	for _, err := range a.Answer(t.Context(), &pb.AnswerRequest{}) {
		if err != nil {
			errs++
			if status.Code(err) != codes.Internal {
				t.Errorf("code = %v, want Internal", status.Code(err))
			}
			continue // the iterator must stop by itself
		}
		events++
	}
	if events != 1 || errs != 1 {
		t.Errorf("got %d events and %d errors, want 1 and 1", events, errs)
	}
}

func TestLeavingAnswerCancelsTheWorker(t *testing.T) {
	stopped := make(chan struct{})
	w := &agenttest.Worker{ID: "a", Script: func(_ *pb.AnswerRequest, s agenttest.Stream) error {
		defer close(stopped)
		if err := s.Send(agenttest.Delta("x")); err != nil {
			return err
		}
		<-s.Context().Done()
		return s.Context().Err()
	}}
	for range w.Start(t, 1, 0).Answer(t.Context(), &pb.AnswerRequest{}) {
		break
	}
	select {
	case <-stopped:
	case <-time.After(5 * time.Second):
		t.Fatal("the worker was not cancelled")
	}
}

// describer is a connection that only counts probes, for a test on fake time.
type describer struct {
	grpc.ClientConnInterface
	probes int
}

func (d *describer) Invoke(_ context.Context, _ string, _, reply any, _ ...grpc.CallOption) error {
	d.probes++
	reply.(*pb.AgentInfo).AgentId = "a"
	return nil
}

func TestWatchProbesAtEachInterval(t *testing.T) {
	synctest.Test(t, func(t *testing.T) { // time passes instantly in here
		conn := &describer{}
		registry := agent.NewRegistry([]*agent.Agent{agent.New("a", conn, 1, 0)}, nil)
		ctx, cancel := context.WithTimeout(t.Context(), 25*time.Second)
		defer cancel()
		registry.Watch(ctx, 10*time.Second)
		if conn.probes != 3 { // at 0, 10 and 20 seconds
			t.Errorf("%d probes, want 3", conn.probes)
		}
	})
}
