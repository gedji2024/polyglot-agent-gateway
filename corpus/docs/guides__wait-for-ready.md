# Wait-for-Ready

### Overview

This is a feature which can be used on a stub which will cause the RPCs to wait
for the server to become available before sending the request.  This allows
for robust batch workflows since transient server problems won't cause failures.
The deadline still applies, so the wait will be interrupted if the deadline is
passed.

When an RPC is created when the channel has failed to connect to the server,
without Wait-for-Ready it will immediately return a failure; with Wait-for-Ready
it will simply be queued until the connection becomes ready.  The default is
**without** Wait-for-Ready.

For detailed semantics see [this][grpc doc].

### How to use Wait-for-Ready

You can specify for a stub whether or not it should use Wait-for-Ready, which
will automatically be passed along when an RPC is created.

 The RPC can still fail for other reasons besides the server not being
ready, so error handling is still necessary.

The following shows the sequence of events that occur, when a client sends a
message to a server, based upon channel state and whether or not Wait-for-Ready
is set.
The following is a state based view

### Alternatives

- Loop (with exponential backoff) until the RPC stops returning transient failures.
  - This could be combined, for efficiency, with implementing an `onReady` Handler
  _(for languages that support this)_.
- Accept failures that might have been avoided by waiting because you want to
  fail fast  

### Language Support

| Language | Example           |
|----------|-------------------|
| Java     | [Java example]    |
| Go       | [Go example]      |
| Python   | [Python example]  |
