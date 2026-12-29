// Package gateway holds the rules of the gateway: choosing agents, bounding and
// timing calls, and recording each one. It knows nothing about the transport
// that brought the request or about the database.
package gateway

import (
	"context"
	"errors"
	"expvar"
	"fmt"
	"log/slog"
	"strings"
	"sync"
	"time"
	"unicode/utf8"

	"github.com/google/uuid"
	"golang.org/x/sync/errgroup"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"

	pb "github.com/gedji2024/polyglot-agent-gateway/gateway/gen/agentgwv1"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/agent"
	"github.com/gedji2024/polyglot-agent-gateway/gateway/internal/limiter"
)

// Errors that a caller can test with errors.Is.
var (
	ErrInvalid      = errors.New("invalid request")
	ErrUnknownAgent = errors.New("unknown agent")
	ErrNoAgent      = errors.New("no agent available")
)

const (
	maxQuestionRunes = 2000
	recordTimeout    = 5 * time.Second
)

var (
	refusedCalls   = expvar.NewInt("agw_refused_calls")
	recordFailures = expvar.NewInt("agw_record_failures")
)

// Run groups the calls made for one request.
type Run struct {
	ID          uuid.UUID
	Kind        string // "ask" or "compare"
	Label       string
	Question    string
	QuestionRef string
}

// Call is the record of one question sent to one agent.
type Call struct {
	ID        uuid.UUID
	RunID     uuid.UUID
	Agent     *pb.AgentInfo
	StartedAt time.Time
	Passages  []*pb.Passage
	Result    *pb.CallResult
}

// Recorder stores runs and calls.
type Recorder interface {
	CreateRun(ctx context.Context, run Run) error
	SaveCall(ctx context.Context, call Call) error
}

// Send delivers an event to the client. It is never called concurrently.
type Send func(*pb.AskEvent) error

// Service answers questions through agents.
type Service struct {
	agents      *agent.Registry
	recorder    Recorder
	maxCallTime time.Duration
}

// New returns a Service. maxCallTime caps each request.
func New(agents *agent.Registry, recorder Recorder, maxCallTime time.Duration) *Service {
	return &Service{agents: agents, recorder: recorder, maxCallTime: maxCallTime}
}

// Ask sends the question to one agent and streams its events. When the request
// names no agent, it tries the candidates in order until one starts answering.
func (s *Service) Ask(ctx context.Context, req *pb.AskRequest, send Send) error {
	if err := checkQuestion(req.GetQuestion()); err != nil {
		return err
	}
	ctx, cancel := context.WithTimeout(ctx, s.maxCallTime)
	defer cancel()

	candidates := s.agents.Candidates()
	if id := req.GetAgentId(); id != "" {
		a, ok := s.agents.Get(id)
		if !ok {
			return fmt.Errorf("%w: %q", ErrUnknownAgent, id)
		}
		candidates = []*agent.Agent{a}
	}
	if len(candidates) == 0 {
		return ErrNoAgent
	}

	run := Run{
		ID: uuid.New(), Kind: "ask", Label: req.GetRunLabel(),
		Question: req.GetQuestion(), QuestionRef: req.GetQuestionRef(),
	}
	created := false
	var err error
	for _, a := range candidates {
		queued := time.Now()
		if err = a.Limiter.Acquire(ctx); err != nil {
			refusedCalls.Add(1)
			if errors.Is(err, limiter.ErrOverloaded) {
				continue // another candidate may have room
			}
			return err
		}
		// The run is written only once a call is admitted, so that refusing
		// work under overload costs no database write.
		if !created {
			if err = s.recorder.CreateRun(ctx, run); err != nil {
				a.Limiter.Release()
				return fmt.Errorf("create run: %w", err)
			}
			created = true
		}
		var started bool
		started, err = s.call(ctx, a, run, time.Since(queued), send)
		a.Limiter.Release()
		if started || status.Code(err) != codes.Unavailable {
			return err
		}
	}
	return err
}

// Compare sends the question to several agents at once and interleaves their
// events. A failing agent is reported in its CallResult and does not stop the
// others; only a broken client stream does.
func (s *Service) Compare(ctx context.Context, req *pb.CompareRequest, send Send) error {
	if err := checkQuestion(req.GetQuestion()); err != nil {
		return err
	}
	ctx, cancel := context.WithTimeout(ctx, s.maxCallTime)
	defer cancel()

	agents, err := s.selectAgents(req.GetAgentIds())
	if err != nil {
		return err
	}
	run := Run{
		ID: uuid.New(), Kind: "compare", Label: req.GetRunLabel(),
		Question: req.GetQuestion(), QuestionRef: req.GetQuestionRef(),
	}
	if err := s.recorder.CreateRun(ctx, run); err != nil {
		return fmt.Errorf("create run: %w", err)
	}

	var mu sync.Mutex // a gRPC stream does not allow concurrent sends
	group, ctx := errgroup.WithContext(ctx)
	for _, a := range agents {
		group.Go(func() error {
			var sendErr error // the first failure to reach the client
			safeSend := func(event *pb.AskEvent) error {
				mu.Lock()
				defer mu.Unlock()
				if sendErr == nil {
					sendErr = send(event)
				}
				return sendErr
			}
			queued := time.Now()
			if err := a.Limiter.Acquire(ctx); err != nil {
				refusedCalls.Add(1)
				return safeSend(refusal(a, err, time.Since(queued)))
			}
			defer a.Limiter.Release()
			_, _ = s.call(ctx, a, run, time.Since(queued), safeSend)
			return sendErr
		})
	}
	return group.Wait()
}

func (s *Service) selectAgents(ids []string) ([]*agent.Agent, error) {
	if len(ids) == 0 {
		if agents := s.agents.Available(); len(agents) > 0 {
			return agents, nil
		}
		return nil, ErrNoAgent
	}
	agents := make([]*agent.Agent, 0, len(ids))
	seen := make(map[string]bool, len(ids))
	for _, id := range ids {
		a, ok := s.agents.Get(id)
		if !ok {
			return nil, fmt.Errorf("%w: %q", ErrUnknownAgent, id)
		}
		if seen[id] {
			return nil, fmt.Errorf("%w: agent %q is listed twice", ErrInvalid, id)
		}
		seen[id] = true
		agents = append(agents, a)
	}
	return agents, nil
}

// call runs one admitted call, forwards its events and records it. started
// tells whether the client has received content, after which trying another
// agent would mix two answers.
func (s *Service) call(ctx context.Context, a *agent.Agent, run Run, waited time.Duration, send Send) (started bool, err error) {
	info, _ := a.Info()
	c := Call{ID: uuid.New(), RunID: run.ID, Agent: info, StartedAt: time.Now()}
	result := &pb.CallResult{QueueMs: waited.Milliseconds()}
	var text strings.Builder // kept so that an interrupted answer is recorded too

	emit := func(event *pb.AskEvent) error {
		event.CallId, event.AgentId = c.ID.String(), a.ID
		return send(event)
	}
	err = emit(&pb.AskEvent{Event: &pb.AskEvent_Started{Started: &pb.CallStarted{RunId: run.ID.String()}}})
	if err == nil {
		request := &pb.AnswerRequest{CallId: c.ID.String(), Question: run.Question}
		for event, streamErr := range a.Answer(ctx, request) {
			if err = streamErr; err != nil {
				break
			}
			switch e := event.GetEvent().(type) {
			case *pb.AnswerEvent_Retrieved:
				started = true
				c.Passages = e.Retrieved.GetPassages()
				err = emit(&pb.AskEvent{Event: &pb.AskEvent_Retrieved{Retrieved: e.Retrieved}})
			case *pb.AnswerEvent_Delta:
				started = true
				if text.Len() == 0 {
					result.FirstTokenMs = time.Since(c.StartedAt).Milliseconds()
				}
				text.WriteString(e.Delta.GetText())
				err = emit(&pb.AskEvent{Event: &pb.AskEvent_Delta{Delta: e.Delta}})
			case *pb.AnswerEvent_Final:
				result.Final = e.Final
			}
			if err != nil {
				break
			}
		}
	}
	if err == nil && result.Final == nil {
		err = status.Error(codes.Internal, "worker ended its stream without a final event")
	}
	if err != nil {
		result.Final = &pb.Final{Text: text.String()}
		result.Error = err.Error()
	}
	result.Status = codeOf(err).String()
	result.LatencyMs = time.Since(c.StartedAt).Milliseconds()
	c.Result = result

	s.record(ctx, c)
	if sendErr := emit(&pb.AskEvent{Event: &pb.AskEvent_Result{Result: result}}); err == nil {
		err = sendErr
	}
	return started, err
}

// record saves the call even when ctx is already cancelled: a call the client
// abandoned is exactly the kind of call worth seeing later. A failure is logged
// and counted, but does not take back an answer already delivered.
func (s *Service) record(ctx context.Context, c Call) {
	ctx, cancel := context.WithTimeout(context.WithoutCancel(ctx), recordTimeout)
	defer cancel()
	if err := s.recorder.SaveCall(ctx, c); err != nil {
		recordFailures.Add(1)
		slog.ErrorContext(ctx, "call not recorded", "call", c.ID, "agent", c.Agent.GetAgentId(), "error", err)
	}
}

func refusal(a *agent.Agent, err error, waited time.Duration) *pb.AskEvent {
	return &pb.AskEvent{AgentId: a.ID, Event: &pb.AskEvent_Result{Result: &pb.CallResult{
		Final: &pb.Final{}, Status: codeOf(err).String(), Error: err.Error(), QueueMs: waited.Milliseconds(),
	}}}
}

// codeOf classifies an error, whether it comes from a worker or from here.
func codeOf(err error) codes.Code {
	switch {
	case errors.Is(err, limiter.ErrOverloaded):
		return codes.ResourceExhausted
	case errors.Is(err, context.Canceled), errors.Is(err, context.DeadlineExceeded):
		return status.FromContextError(err).Code()
	default:
		return status.Code(err)
	}
}

func checkQuestion(q string) error {
	switch {
	case strings.TrimSpace(q) == "":
		return fmt.Errorf("%w: question is empty", ErrInvalid)
	case !utf8.ValidString(q):
		return fmt.Errorf("%w: question is not valid UTF-8", ErrInvalid)
	case utf8.RuneCountInString(q) > maxQuestionRunes:
		return fmt.Errorf("%w: question is longer than %d characters", ErrInvalid, maxQuestionRunes)
	}
	return nil
}
