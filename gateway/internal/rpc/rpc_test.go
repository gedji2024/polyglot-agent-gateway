package rpc

import (
	"context"
	"errors"
	"fmt"
	"io"
	"testing"
	"time"

	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"

	pb "github.com/gedji2024/polyglot-agent-gateway/gateway/gen/agentgwv1"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/agent"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/agenttest"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/gateway"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/limiter"
)

func TestToStatus(t *testing.T) {
	tests := []struct {
		err  error
		want codes.Code
	}{
		{nil, codes.OK},
		{fmt.Errorf("%w: empty", gateway.ErrInvalid), codes.InvalidArgument},
		{fmt.Errorf("%w: x", gateway.ErrUnknownAgent), codes.NotFound},
		{gateway.ErrNoAgent, codes.Unavailable},
		{limiter.ErrOverloaded, codes.ResourceExhausted},
		{context.Canceled, codes.Canceled},
		{fmt.Errorf("waiting: %w", context.DeadlineExceeded), codes.DeadlineExceeded},
		{status.Error(codes.Aborted, "from a worker"), codes.Aborted},
		{errors.New("password=secret"), codes.Internal},
	}
	for _, tt := range tests {
		t.Run(fmt.Sprint(tt.err), func(t *testing.T) {
			got := toStatus(tt.err)
			if status.Code(got) != tt.want {
				t.Errorf("code = %v, want %v", status.Code(got), tt.want)
			}
			if tt.want == codes.Internal && status.Convert(got).Message() != "internal error" {
				t.Errorf("the message leaks details: %v", got)
			}
		})
	}
}

type noRecorder struct{}

func (noRecorder) CreateRun(context.Context, gateway.Run) error { return nil }
func (noRecorder) SaveCall(context.Context, gateway.Call) error { return nil }

// client returns a client of a whole gateway: two real gRPC hops, in memory.
func client(t *testing.T, w *agenttest.Worker) pb.GatewayClient {
	registry := agent.NewRegistry([]*agent.Agent{w.Start(t, 1, 0)}, nil)
	server := grpc.NewServer(grpc.StreamInterceptor(Interceptor))
	pb.RegisterGatewayServer(server, NewServer(gateway.New(registry, noRecorder{}, time.Minute), registry))
	return pb.NewGatewayClient(agenttest.Dial(t, server))
}

func drain(stream grpc.ServerStreamingClient[pb.AskEvent]) (last *pb.AskEvent, err error) {
	for {
		event, err := stream.Recv()
		if err == io.EOF {
			return last, nil
		}
		if err != nil {
			return last, err
		}
		last = event
	}
}

func TestEndToEnd(t *testing.T) {
	c := client(t, &agenttest.Worker{ID: "a", Script: agenttest.Say(nil, agenttest.Delta("4"), agenttest.Final("4"))})

	list, err := c.ListAgents(t.Context(), &pb.ListAgentsRequest{})
	if err != nil || len(list.GetAgents()) != 1 || !list.GetAgents()[0].GetAvailable() {
		t.Fatalf("ListAgents() = %v, %v", list, err)
	}
	ask, err := c.Ask(t.Context(), &pb.AskRequest{Question: "2+2?"})
	if err != nil {
		t.Fatal(err)
	}
	if last, err := drain(ask); err != nil || last.GetResult().GetFinal().GetText() != "4" {
		t.Errorf("Ask ended with %v, %v", last, err)
	}
	compare, err := c.Compare(t.Context(), &pb.CompareRequest{Question: "2+2?"})
	if err != nil {
		t.Fatal(err)
	}
	if last, err := drain(compare); err != nil || last.GetResult().GetStatus() != "OK" {
		t.Errorf("Compare ended with %v, %v", last, err)
	}
}

func TestClientDeadlineReachesTheWorker(t *testing.T) {
	stopped := make(chan bool, 1)
	c := client(t, &agenttest.Worker{ID: "a", Script: func(r *pb.AnswerRequest, s agenttest.Stream) error {
		_, hasDeadline := s.Context().Deadline()
		err := agenttest.Block(r, s)
		stopped <- hasDeadline
		return err
	}})
	ctx, cancel := context.WithTimeout(t.Context(), 200*time.Millisecond)
	defer cancel()
	stream, err := c.Ask(ctx, &pb.AskRequest{Question: "q"})
	if err != nil {
		t.Fatal(err)
	}
	if _, err := drain(stream); status.Code(err) != codes.DeadlineExceeded {
		t.Errorf("error = %v, want DeadlineExceeded", err)
	}
	select {
	case hasDeadline := <-stopped:
		if !hasDeadline {
			t.Error("the worker did not know the deadline")
		}
	case <-time.After(5 * time.Second):
		t.Error("the worker kept running")
	}
}

func TestInterceptorRecoversFromPanic(t *testing.T) {
	err := Interceptor(nil, nil, &grpc.StreamServerInfo{}, func(any, grpc.ServerStream) error { panic("bug") })
	if status.Code(err) != codes.Internal {
		t.Errorf("error = %v, want Internal", err)
	}
}
