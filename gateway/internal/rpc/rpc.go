// Package rpc exposes the gateway service over gRPC.
package rpc

import (
	"context"
	"errors"
	"log/slog"
	"runtime/debug"
	"time"

	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"

	pb "github.com/gedji2024/polyglot-agent-gateway/gateway/gen/agentgwv1"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/agent"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/gateway"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/limiter"
)

// Server implements pb.GatewayServer. It only translates: requests to calls on
// the service, and Go errors to gRPC status codes.
type Server struct {
	pb.UnimplementedGatewayServer
	service *gateway.Service
	agents  *agent.Registry
}

// NewServer returns a Server.
func NewServer(service *gateway.Service, agents *agent.Registry) *Server {
	return &Server{service: service, agents: agents}
}

// ListAgents reports every configured agent and its current load.
func (s *Server) ListAgents(context.Context, *pb.ListAgentsRequest) (*pb.ListAgentsResponse, error) {
	resp := &pb.ListAgentsResponse{}
	for _, a := range s.agents.All() {
		info, ok := a.Info()
		resp.Agents = append(resp.Agents, &pb.AgentStatus{Info: info, Available: ok, InFlight: int32(a.Limiter.Load())})
	}
	return resp, nil
}

// Ask streams one agent's answer.
func (s *Server) Ask(req *pb.AskRequest, stream grpc.ServerStreamingServer[pb.AskEvent]) error {
	return toStatus(s.service.Ask(stream.Context(), req, stream.Send))
}

// Compare streams the answers of several agents.
func (s *Server) Compare(req *pb.CompareRequest, stream grpc.ServerStreamingServer[pb.AskEvent]) error {
	return toStatus(s.service.Compare(stream.Context(), req, stream.Send))
}

func toStatus(err error) error {
	switch {
	case err == nil:
		return nil
	case errors.Is(err, gateway.ErrInvalid):
		return status.Error(codes.InvalidArgument, err.Error())
	case errors.Is(err, gateway.ErrUnknownAgent):
		return status.Error(codes.NotFound, err.Error())
	case errors.Is(err, gateway.ErrNoAgent):
		return status.Error(codes.Unavailable, err.Error())
	case errors.Is(err, limiter.ErrOverloaded):
		return status.Error(codes.ResourceExhausted, "all slots are busy and the queue is full, retry later")
	case errors.Is(err, context.Canceled), errors.Is(err, context.DeadlineExceeded):
		return status.FromContextError(err).Err()
	}
	if s, ok := status.FromError(err); ok {
		return s.Err()
	}
	slog.Error("internal error", "error", err)
	return status.Error(codes.Internal, "internal error") // details stay in the log
}

// Interceptor logs each streaming call and turns a panic into an INTERNAL
// status, so that one bad request cannot stop the process.
func Interceptor(srv any, stream grpc.ServerStream, info *grpc.StreamServerInfo, next grpc.StreamHandler) (err error) {
	start := time.Now()
	defer func() {
		if p := recover(); p != nil {
			slog.Error("panic in handler", "method", info.FullMethod, "panic", p, "stack", string(debug.Stack()))
			err = status.Error(codes.Internal, "internal error")
		}
		slog.Debug("rpc", "method", info.FullMethod, "code", status.Code(err).String(), "took", time.Since(start))
	}()
	return next(srv, stream)
}
