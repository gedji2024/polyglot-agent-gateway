//! Runs the load generator against a small fake gateway with known behaviour.

use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use loadclient::pb::gateway_server::{Gateway, GatewayServer};
use loadclient::pb::{self, ask_event::Event};
use loadclient::{Plan, Shape, run};
use tokio::net::TcpListener;
use tokio::sync::Mutex;
use tokio::time::sleep;
use tokio_stream::wrappers::TcpListenerStream;
use tonic::transport::{Channel, Endpoint, Server};
use tonic::{Request, Response, Status};

type Events = tokio_stream::Iter<std::vec::IntoIter<Result<pb::AskEvent, Status>>>;

#[derive(Default)]
struct Fake {
    calls: AtomicU64,
    /// Answers one call at a time when set, after this delay.
    serial: Option<(Mutex<()>, Duration)>,
    refuse_every_second: bool,
    forget_result: bool,
}

#[tonic::async_trait]
impl Gateway for Fake {
    type AskStream = Events;
    type CompareStream = Events;

    async fn ask(&self, _: Request<pb::AskRequest>) -> Result<Response<Events>, Status> {
        let number = self.calls.fetch_add(1, Ordering::Relaxed);
        if self.refuse_every_second && number % 2 == 1 {
            return Err(Status::resource_exhausted("full"));
        }
        if let Some((lock, delay)) = &self.serial {
            let _turn = lock.lock().await;
            sleep(*delay).await;
        }
        let event = |event| Ok(pb::AskEvent { event: Some(event), ..Default::default() });
        let mut events = vec![event(Event::Delta(pb::TextDelta { text: "hi".into() }))];
        if !self.forget_result {
            events.push(event(Event::Result(pb::CallResult::default())));
        }
        Ok(Response::new(tokio_stream::iter(events)))
    }

    async fn compare(&self, _: Request<pb::CompareRequest>) -> Result<Response<Events>, Status> {
        Err(Status::unimplemented("not used"))
    }

    async fn list_agents(
        &self,
        _: Request<pb::ListAgentsRequest>,
    ) -> Result<Response<pb::ListAgentsResponse>, Status> {
        Err(Status::unimplemented("not used"))
    }
}

async fn serve(fake: Fake) -> (Channel, Arc<Fake>) {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    let fake = Arc::new(fake);
    let service = GatewayServer::from_arc(fake.clone());
    tokio::spawn(
        Server::builder().add_service(service).serve_with_incoming(TcpListenerStream::new(listener)),
    );
    let channel = Endpoint::from_shared(format!("http://{address}")).unwrap().connect().await.unwrap();
    (channel, fake)
}

fn plan(shape: Shape, duration_ms: u64) -> Plan {
    Plan {
        shape,
        agent: "stub".into(),
        duration: Duration::from_millis(duration_ms),
        timeout: Duration::from_secs(5),
        label: "test".into(),
    }
}

#[tokio::test]
async fn open_loop_sends_the_planned_number_of_calls() {
    let (channel, fake) = serve(Fake::default()).await;
    let report = run(channel, &plan(Shape::Open { rate: 200.0 }, 500)).await;
    assert_eq!(report.calls, 100);
    assert_eq!(report.by_status["OK"], 100);
    assert_eq!(fake.calls.load(Ordering::Relaxed), 100);
}

#[tokio::test]
async fn refusals_are_counted_apart_from_answers() {
    let (channel, _) = serve(Fake { refuse_every_second: true, ..Default::default() }).await;
    let report = run(channel, &plan(Shape::Open { rate: 200.0 }, 200)).await;
    assert_eq!(report.by_status["OK"], 20);
    assert_eq!(report.by_status["RESOURCE_EXHAUSTED"], 20);
    assert_eq!(report.ok_latency.count, 20);
    assert_eq!(report.refused_latency.count, 20);
}

/// 20 calls due within 100 ms at a server that needs 20 ms for each, one by one:
/// the last answer comes after 400 ms, about 300 ms after it was due.
#[tokio::test]
async fn open_loop_latency_includes_the_wait_behind_other_calls() {
    let (channel, _) =
        serve(Fake { serial: Some((Mutex::new(()), Duration::from_millis(20))), ..Default::default() }).await;
    let report = run(channel, &plan(Shape::Open { rate: 200.0 }, 100)).await;
    assert_eq!(report.by_status["OK"], 20);
    assert!(report.ok_latency.max_ms >= 280.0, "max was {} ms", report.ok_latency.max_ms);
}

#[tokio::test]
async fn closed_loop_never_has_more_calls_than_callers() {
    let (channel, _) =
        serve(Fake { serial: Some((Mutex::new(()), Duration::from_millis(20))), ..Default::default() }).await;
    let report = run(channel, &plan(Shape::Closed { callers: 2 }, 200)).await;
    // One answer per 20 ms at most, and each caller waits for at most one other.
    assert!(report.calls <= 12, "{} calls", report.calls);
    assert!(report.ok_latency.p50_ms < 80.0, "p50 was {} ms", report.ok_latency.p50_ms);
}

#[tokio::test]
async fn a_stream_without_a_result_is_not_a_success() {
    let (channel, _) = serve(Fake { forget_result: true, ..Default::default() }).await;
    let report = run(channel, &plan(Shape::Open { rate: 100.0 }, 50)).await;
    assert_eq!(report.by_status["DATA_LOSS"], 5);
    assert_eq!(report.ok_latency.count, 0);
}
