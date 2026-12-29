// Package agent knows the workers: how to reach them, whether they answer, and
// how many calls each one may run.
package agent

import (
	"context"
	"fmt"
	"io"
	"iter"
	"sync/atomic"

	"google.golang.org/grpc"

	pb "github.com/gedji2024/polyglot-agent-gateway/gateway/gen/agentgwv1"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/limiter"
)

// Agent is one worker and its concurrency limit. Each agent has its own limit so
// that a slow one cannot use up the capacity of the others.
type Agent struct {
	ID      string
	Limiter *limiter.Limiter

	client pb.AgentWorkerClient
	// info is nil until the worker has answered, and again when it stops.
	info atomic.Pointer[pb.AgentInfo]
}

// New returns an Agent that talks to the worker behind conn.
func New(id string, conn grpc.ClientConnInterface, slots, queue int) *Agent {
	return &Agent{ID: id, Limiter: limiter.New(slots, queue), client: pb.NewAgentWorkerClient(conn)}
}

// Info describes the worker. ok is false when it did not answer the last probe.
func (a *Agent) Info() (info *pb.AgentInfo, ok bool) {
	if info = a.info.Load(); info != nil {
		return info, true
	}
	return &pb.AgentInfo{AgentId: a.ID}, false
}

// Probe asks the worker to describe itself and stores the result.
func (a *Agent) Probe(ctx context.Context) error {
	info, err := a.client.Describe(ctx, &pb.DescribeRequest{})
	if err == nil && info.GetAgentId() != a.ID {
		err = fmt.Errorf("worker at the address of %q says it is %q", a.ID, info.GetAgentId())
	}
	if err != nil {
		a.info.Store(nil)
		return err
	}
	a.info.Store(info)
	return nil
}

// Answer streams the worker's events. Iteration stops after the first error.
// Leaving the loop early cancels the call on the worker.
func (a *Agent) Answer(ctx context.Context, req *pb.AnswerRequest) iter.Seq2[*pb.AnswerEvent, error] {
	return func(yield func(*pb.AnswerEvent, error) bool) {
		ctx, cancel := context.WithCancel(ctx)
		defer cancel()

		stream, err := a.client.Answer(ctx, req)
		if err != nil {
			yield(nil, err)
			return
		}
		for {
			event, err := stream.Recv()
			if err == io.EOF {
				return
			}
			if !yield(event, err) || err != nil {
				return
			}
		}
	}
}
