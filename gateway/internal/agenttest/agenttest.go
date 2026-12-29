// Package agenttest runs scripted workers in memory, over real gRPC but without
// a network port.
package agenttest

import (
	"context"
	"net"
	"sync/atomic"
	"testing"

	"google.golang.org/grpc"
	"google.golang.org/grpc/credentials/insecure"
	"google.golang.org/grpc/test/bufconn"

	pb "github.com/gedji2024/polyglot-agent-gateway/gateway/gen/agentgwv1"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/agent"
)

// Stream is what a worker sends its events to.
type Stream = grpc.ServerStreamingServer[pb.AnswerEvent]

// Worker is a scripted agent.
type Worker struct {
	pb.UnimplementedAgentWorkerServer
	ID     string
	Script func(*pb.AnswerRequest, Stream) error
	// Calls counts the Answer calls received.
	Calls atomic.Int32
}

// Describe implements pb.AgentWorkerServer.
func (w *Worker) Describe(context.Context, *pb.DescribeRequest) (*pb.AgentInfo, error) {
	return &pb.AgentInfo{AgentId: w.ID, Framework: "scripted", FrameworkVersion: "1", Model: "none"}, nil
}

// Answer implements pb.AgentWorkerServer.
func (w *Worker) Answer(req *pb.AnswerRequest, stream Stream) error {
	w.Calls.Add(1)
	return w.Script(req, stream)
}

// Dial starts server in memory and returns a connection to it. Both are closed
// at the end of the test.
func Dial(t testing.TB, server *grpc.Server) *grpc.ClientConn {
	t.Helper()
	listener := bufconn.Listen(1 << 20)
	go server.Serve(listener)
	t.Cleanup(server.Stop)
	conn, err := grpc.NewClient("passthrough:///memory",
		grpc.WithContextDialer(func(ctx context.Context, _ string) (net.Conn, error) { return listener.DialContext(ctx) }),
		grpc.WithTransportCredentials(insecure.NewCredentials()))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { conn.Close() })
	return conn
}

// Start runs the worker and returns an agent that has already probed it.
func (w *Worker) Start(t testing.TB, slots, queue int) *agent.Agent {
	t.Helper()
	server := grpc.NewServer()
	pb.RegisterAgentWorkerServer(server, w)
	a := agent.New(w.ID, Dial(t, server), slots, queue)
	if err := a.Probe(context.Background()); err != nil {
		t.Fatal(err)
	}
	return a
}

// Retrieved, Delta and Final build worker events.
func Retrieved(docs ...string) *pb.AnswerEvent {
	r := &pb.Retrieved{}
	for i, doc := range docs {
		r.Passages = append(r.Passages, &pb.Passage{DocId: doc, ChunkId: doc + "#0", Rank: int32(i + 1), Score: 1 / float64(i+1)})
	}
	return &pb.AnswerEvent{Event: &pb.AnswerEvent_Retrieved{Retrieved: r}}
}

func Delta(text string) *pb.AnswerEvent {
	return &pb.AnswerEvent{Event: &pb.AnswerEvent_Delta{Delta: &pb.TextDelta{Text: text}}}
}

func Final(text string) *pb.AnswerEvent {
	return &pb.AnswerEvent{Event: &pb.AnswerEvent_Final{Final: &pb.Final{Text: text, PromptTokens: 10, CompletionTokens: 2, ModelCalls: 1}}}
}

// Say returns a script that sends events, then ends with err.
func Say(err error, events ...*pb.AnswerEvent) func(*pb.AnswerRequest, Stream) error {
	return func(_ *pb.AnswerRequest, stream Stream) error {
		for _, e := range events {
			if sendErr := stream.Send(e); sendErr != nil {
				return sendErr
			}
		}
		return err
	}
}

// Block is a script that waits until the caller gives up.
func Block(_ *pb.AnswerRequest, stream Stream) error {
	<-stream.Context().Done()
	return stream.Context().Err()
}
