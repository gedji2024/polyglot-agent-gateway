// Command stubworker is a synthetic agent for load tests. It uses no model: it
// waits a fixed time and returns fixed text, so that a load test measures the
// gateway and not a language model.
package main

import (
	"context"
	"flag"
	"log"
	"net"
	"time"

	"google.golang.org/grpc"
	"google.golang.org/grpc/status"

	pb "github.com/gedji2024/polyglot-agent-gateway/gateway/gen/agentgwv1"
)

type worker struct {
	pb.UnimplementedAgentWorkerServer
	id     string
	delay  time.Duration
	tokens int
}

func (w *worker) Describe(context.Context, *pb.DescribeRequest) (*pb.AgentInfo, error) {
	return &pb.AgentInfo{
		AgentId: w.id, Framework: "stub", FrameworkVersion: "-", Model: "none",
		Description: "synthetic worker for load tests, no model",
	}, nil
}

func (w *worker) Answer(_ *pb.AnswerRequest, stream grpc.ServerStreamingServer[pb.AnswerEvent]) error {
	pause := time.NewTicker(max(w.delay/time.Duration(w.tokens), time.Microsecond))
	defer pause.Stop()
	for range w.tokens {
		select {
		case <-stream.Context().Done():
			return status.FromContextError(stream.Context().Err()).Err()
		case <-pause.C:
		}
		if err := stream.Send(&pb.AnswerEvent{Event: &pb.AnswerEvent_Delta{Delta: &pb.TextDelta{Text: "stub "}}}); err != nil {
			return err
		}
	}
	return stream.Send(&pb.AnswerEvent{Event: &pb.AnswerEvent_Final{Final: &pb.Final{
		Text: "synthetic answer", CompletionTokens: int32(w.tokens),
	}}})
}

func main() {
	addr := flag.String("addr", "127.0.0.1:7199", "address to listen on")
	id := flag.String("id", "stub", "agent id to announce")
	delay := flag.Duration("delay", 50*time.Millisecond, "total time of one answer")
	tokens := flag.Int("tokens", 5, "number of text events in one answer")
	flag.Parse()
	if *tokens < 1 {
		log.Fatal("-tokens must be at least 1")
	}

	listener, err := net.Listen("tcp", *addr)
	if err != nil {
		log.Fatal(err)
	}
	server := grpc.NewServer()
	pb.RegisterAgentWorkerServer(server, &worker{id: *id, delay: *delay, tokens: *tokens})
	log.Printf("stub worker %q on %s, %s per answer", *id, *addr, *delay)
	log.Fatal(server.Serve(listener))
}
