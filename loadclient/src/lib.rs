//! Load generator for the gateway's `Ask` call.
//!
//! Two shapes of load:
//! - closed loop: N callers, each waits for its answer before asking again. The
//!   load slows down when the server does, so it finds the maximum throughput.
//! - open loop: calls start on a fixed schedule whatever the server does, like
//!   independent users. This is the one that shows overload.
//!
//! In open loop, latency runs from the moment the call was *due*, not from the
//! moment it was sent. Otherwise a stalled client would hide the wait it caused
//! ("coordinated omission").

use std::collections::BTreeMap;
use std::time::Duration;

use hdrhistogram::Histogram;
use serde::Serialize;
use tokio::sync::mpsc;
use tokio::task::JoinSet;
use tokio::time::{Instant, sleep_until};
use tonic::transport::Channel;
use tonic::{Code, Request, Status};

pub mod pb {
    tonic::include_proto!("agentgw.v1");
}

use pb::ask_event::Event;
use pb::gateway_client::GatewayClient;

#[derive(Clone, Copy, Debug, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Shape {
    /// Number of callers.
    Closed { callers: usize },
    /// Calls per second.
    Open { rate: f64 },
}

#[derive(Clone, Debug)]
pub struct Plan {
    pub shape: Shape,
    pub agent: String,
    pub duration: Duration,
    pub timeout: Duration,
    pub label: String,
}

/// What happened to one call.
struct Outcome {
    status: &'static str,
    total: Duration,
    first_text: Option<Duration>,
}

#[derive(Debug, Serialize)]
pub struct Latency {
    pub count: u64,
    pub p50_ms: f64,
    pub p95_ms: f64,
    pub p99_ms: f64,
    pub max_ms: f64,
}

#[derive(Debug, Serialize)]
pub struct Report {
    pub label: String,
    pub shape: Shape,
    pub duration_s: f64,
    /// From the first call due to the last call finished.
    pub elapsed_s: f64,
    pub calls: u64,
    pub by_status: BTreeMap<&'static str, u64>,
    pub ok_per_s: f64,
    pub ok_latency: Latency,
    pub ok_first_text: Latency,
    /// How long a refused caller waited to be told so.
    pub refused_latency: Latency,
}

/// Runs the plan to the end and waits for every call that was started.
pub async fn run(channel: Channel, plan: &Plan) -> Report {
    let (outcomes, mut inbox) = mpsc::unbounded_channel();
    let start = Instant::now();
    let end = start + plan.duration;
    let mut tasks = JoinSet::new();

    match plan.shape {
        Shape::Closed { callers } => {
            for _ in 0..callers {
                let (client, plan, outcomes) =
                    (GatewayClient::new(channel.clone()), plan.clone(), outcomes.clone());
                tasks.spawn(async move {
                    while Instant::now() < end {
                        // The receiver outlives every task, so a send cannot fail.
                        let _ = outcomes.send(ask(client.clone(), &plan, Instant::now()).await);
                    }
                });
            }
        }
        Shape::Open { rate } => {
            let calls = (plan.duration.as_secs_f64() * rate).round() as u64;
            for number in 0..calls {
                // Computed from the start, so that small delays do not add up.
                let due = start + Duration::from_secs_f64(number as f64 / rate);
                sleep_until(due).await;
                let (client, plan, outcomes) =
                    (GatewayClient::new(channel.clone()), plan.clone(), outcomes.clone());
                tasks.spawn(async move {
                    let _ = outcomes.send(ask(client, &plan, due).await);
                });
            }
        }
    }
    drop(outcomes); // the inbox closes when the last task ends

    let mut tally = Tally::new();
    while let Some(outcome) = inbox.recv().await {
        tally.add(&outcome);
    }
    tally.report(plan, start.elapsed())
}

async fn ask(client: GatewayClient<Channel>, plan: &Plan, due: Instant) -> Outcome {
    let mut first_text = None;
    let result = ask_once(client, plan, || first_text = Some(due.elapsed())).await;
    Outcome {
        status: match &result {
            Ok(()) => "OK",
            Err(status) => code_name(status.code()),
        },
        total: due.elapsed(),
        first_text,
    }
}

async fn ask_once(
    mut client: GatewayClient<Channel>,
    plan: &Plan,
    mut on_first_text: impl FnMut(),
) -> Result<(), Status> {
    let mut request = Request::new(pb::AskRequest {
        question: "Load test question".into(),
        agent_id: plan.agent.clone(),
        run_label: plan.label.clone(),
        question_ref: String::new(),
    });
    request.set_timeout(plan.timeout);
    let mut stream = client.ask(request).await?.into_inner();
    let (mut seen_text, mut finished) = (false, false);
    while let Some(message) = stream.message().await? {
        match message.event {
            Some(Event::Delta(_)) if !seen_text => {
                seen_text = true;
                on_first_text();
            }
            Some(Event::Result(_)) => finished = true,
            _ => {}
        }
    }
    // A stream that ends without its result is a bug in the server, not a success.
    if finished { Ok(()) } else { Err(Status::data_loss("no result")) }
}

struct Tally {
    by_status: BTreeMap<&'static str, u64>,
    ok: Histogram<u64>,
    first_text: Histogram<u64>,
    refused: Histogram<u64>,
}

impl Tally {
    fn new() -> Self {
        // Microseconds, three significant digits, growing as needed.
        let histogram = || Histogram::new(3).expect("3 is a valid precision");
        Self { by_status: BTreeMap::new(), ok: histogram(), first_text: histogram(), refused: histogram() }
    }

    fn add(&mut self, outcome: &Outcome) {
        *self.by_status.entry(outcome.status).or_default() += 1;
        match outcome.status {
            "OK" => {
                record(&mut self.ok, outcome.total);
                if let Some(first) = outcome.first_text {
                    record(&mut self.first_text, first);
                }
            }
            "RESOURCE_EXHAUSTED" => record(&mut self.refused, outcome.total),
            _ => {}
        }
    }

    fn report(self, plan: &Plan, elapsed: Duration) -> Report {
        Report {
            label: plan.label.clone(),
            shape: plan.shape,
            duration_s: plan.duration.as_secs_f64(),
            elapsed_s: elapsed.as_secs_f64(),
            calls: self.by_status.values().sum(),
            ok_per_s: self.ok.len() as f64 / elapsed.as_secs_f64(),
            ok_latency: summary(&self.ok),
            ok_first_text: summary(&self.first_text),
            refused_latency: summary(&self.refused),
            by_status: self.by_status,
        }
    }
}

fn record(histogram: &mut Histogram<u64>, duration: Duration) {
    let micros = u64::try_from(duration.as_micros()).unwrap_or(u64::MAX);
    histogram.record(micros).expect("a resizable histogram accepts any value");
}

fn summary(histogram: &Histogram<u64>) -> Latency {
    let ms = |micros: u64| micros as f64 / 1000.0;
    Latency {
        count: histogram.len(),
        p50_ms: ms(histogram.value_at_quantile(0.50)),
        p95_ms: ms(histogram.value_at_quantile(0.95)),
        p99_ms: ms(histogram.value_at_quantile(0.99)),
        max_ms: ms(histogram.max()),
    }
}

fn code_name(code: Code) -> &'static str {
    match code {
        Code::Cancelled => "CANCELLED",
        Code::DeadlineExceeded => "DEADLINE_EXCEEDED",
        Code::NotFound => "NOT_FOUND",
        Code::InvalidArgument => "INVALID_ARGUMENT",
        Code::ResourceExhausted => "RESOURCE_EXHAUSTED",
        Code::Unavailable => "UNAVAILABLE",
        Code::Internal => "INTERNAL",
        Code::DataLoss => "DATA_LOSS",
        _ => "OTHER",
    }
}
