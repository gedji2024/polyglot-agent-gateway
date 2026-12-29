fn main() -> std::io::Result<()> {
    // The server half is only used by the tests.
    tonic_prost_build::configure().compile_protos(&["../proto/agentgw/v1/agentgw.proto"], &["../proto"])
}
