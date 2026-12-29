//! Command line of the load generator. Prints one JSON report.

use std::error::Error;
use std::time::Duration;

use clap::{ArgGroup, Parser};
use loadclient::{Plan, Shape, run};
use tonic::transport::Endpoint;

/// Measures throughput and latency of the gateway.
#[derive(Parser)]
#[command(group(ArgGroup::new("shape").required(true).args(["callers", "rate"])))]
struct Args {
    /// Address of the gateway
    #[arg(long, default_value = "http://127.0.0.1:7000")]
    gateway: String,
    /// Agent to ask
    #[arg(long, default_value = "stub")]
    agent: String,
    /// Closed loop: number of callers that wait for each answer
    #[arg(long, value_parser = clap::value_parser!(u16).range(1..))]
    callers: Option<u16>,
    /// Open loop: calls started per second, whatever the server does
    #[arg(long, value_parser = positive)]
    rate: Option<f64>,
    /// Seconds during which calls are started
    #[arg(long, default_value_t = 10)]
    seconds: u64,
    /// Deadline of one call, in milliseconds
    #[arg(long, default_value_t = 5000)]
    timeout_ms: u64,
    /// Name saved with each call
    #[arg(long, default_value = "load")]
    label: String,
}

fn positive(text: &str) -> Result<f64, String> {
    match text.parse::<f64>() {
        Ok(rate) if rate > 0.0 && rate <= 100_000.0 => Ok(rate),
        _ => Err("expected a number above 0 and up to 100000".into()),
    }
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn Error>> {
    let args = Args::parse();
    let shape = match (args.callers, args.rate) {
        (Some(callers), _) => Shape::Closed { callers: callers.into() },
        (_, Some(rate)) => Shape::Open { rate },
        _ => unreachable!("clap requires one of the two"),
    };
    let plan = Plan {
        shape,
        agent: args.agent,
        duration: Duration::from_secs(args.seconds),
        timeout: Duration::from_millis(args.timeout_ms),
        label: args.label,
    };
    let channel = Endpoint::from_shared(args.gateway)?.connect().await?;
    println!("{}", serde_json::to_string(&run(channel, &plan).await)?);
    Ok(())
}
