# Safety Barriers, Lifecycle, and Live-Parent Derivation

[Chinese version](lifecycle_zh.md)

[Back to overview](README.md)

Fast paths must distinguish resource preparation, request acceptance, runtime completion, and completion of user work. State transitions must preserve authorization, durability, and ownership constraints. See [Source map S18–S20](source-map.md#s18) for implementation entry points.

## Three lifecycle levels

| Level | Representative state or object | What it guarantees |
| --- | --- | --- |
| Control-plane acceptance | Instance ID, starting state, durable assignment, and route | The request has been accepted and has traceable ownership |
| Runtime completion | Disk commit, VM restore, Guest ACK, and required initialization | The relevant restore steps have completed and usable-state publication may proceed |
| User-work completion | Actual command result, file synchronization, or application health check | Only that this particular workload has completed |

SQLite provides durable control state. Pre-created files and parallel I/O can reduce waiting, but authoritative instance state must pass through a durable commit. State publication remains subject to completion ordering and final barriers.

## Authentication results can be reused only within their scope

Slot materials bind an exact source, credential scope, configuration, file version, and device graph; claim consumes them once. The shared controller receives constrained capabilities and must not manipulate host resources through arbitrary user-supplied paths or PIDs.

Read-only file capabilities and content verification jointly constrain the local fast path. Keys are not handed to the Guest or to a VMM that does not need them. Missing caches or changed sources require fallback or rejection, not skipped verification to preserve latency.

## Direct fork of a running parent sandbox

This capability differs from restoring a prepared template. The current `native-private` path inherits actual running state and uses CoW on private host RAM to isolate parent and child writes. The parent VM retains its existing KVM objects; the child establishes independent KVM/device state.

```mermaid
sequenceDiagram
  participant H as Host control
  participant P as Parent VM
  participant D as Disk owners
  participant F as Single-threaded VMM fork point
  participant C as Child VM
  H->>P: Drain execution and quiesce guest
  H->>D: Pause, drain and commit checkpoint
  H->>P: Pause vCPUs and freeze device state
  P->>F: Stop and join required host workers
  F->>F: Verify safe thread and resource state
  F->>C: Host fork with inherited private RAM
  F-->>P: Retain parent KVM and rebuild required workers
  C->>C: Create independent KVM and restore devices
  D-->>C: Bind independent persistent disk head
  H->>P: Reattach and resume parent
  H->>C: Renew identity and resume child
  C-->>H: Guest and transport ACKs
  H-->>H: Publish completion after required joins
```

The diagram describes dependencies, not a guarantee that every implementation operation executes in exactly the serial position shown. Parent pause duration should be measured from pause ACK to resume ACK, not replaced by fork API response time or the duration of an internal KVM call.

### Why an ordinary multithreaded VMM cannot simply call fork

Other host threads may hold locks, own allocator state, or be writing Guest RAM. Only the calling thread survives in the child, potentially leaving inherited locks that cannot be released. External vhost-user processes writing through shared mappings do not automatically participate in anonymous private-RAM CoW either.

The current direct private-RAM path places the required Guest-memory writers under the VMM's safety barriers. Disk backends use a bounded disk-offset read/write/flush protocol rather than writing shared Guest RAM directly from an external process. Before fork, relevant threads are stopped and joined and the safe state is checked. After fork, each side rebuilds the threads, FDs, and device connections it requires.

An instance still undergoing on-demand restore must first satisfy the relevant remaining-page and handler-quiescence requirements before entering the safe fork boundary. That cost belongs to the request and cannot be moved outside its measurement window.

### CoW does not automatically isolate all state

Private-write isolation in host page tables does not replace disk branching, network identity renewal, Guest entropy handling, or connection cleanup. A child VM needs its own API, serial, and vsock paths and identity. Application PRNG state copied inside processes also does not all change automatically when the host injects fresh entropy.

## Network identity and connection isolation

Each child has an exclusive TAP/provider lease, MAC, and corresponding network configuration. Before identity renewal completes, gating prevents inherited state from producing unintended network traffic. The relevant boundary is released only after Guest acknowledgment and the required MUX/initialization steps.

When deriving from a running parent, the child's inherited external TCP connections cannot continue impersonating the parent's connections. Cleanup and acknowledgment happen on the child side without affecting the parent's connections. An idle template's assumption of no established connections cannot be imposed on an arbitrary running parent. Envd listening state must also be handled according to the actual Guest ABI.

External network work that does not affect local commands may be prepared early or run in parallel according to dependencies. Required identity renewal and network isolation remain prerequisites for Ready.

## Ownership bounds cancellation, deletion, and reclamation

```mermaid
flowchart TB
  Lease["Instance lease / authenticated run identity"] --> VM["VM + pidfd / reaper ownership"]
  Lease --> Net["Exclusive network capability"]
  Lease --> Disk["Private writer + checkpoint pins"]
  Lease --> Source["Read-only source and cache leases"]
  Lease --> Jobs["Owned async tasks"]
  Stop["Cancel / delete"] --> Join["Cancel and join jobs"]
  Join --> Close["Close instance resources"]
  Close --> Release["Release pins and leases"]
  Release --> GC["Reclaim only unreferenced data"]
```

Child processes use validated pidfds and ownership handoff so that a recycled numeric PID cannot cause another process to be deleted. Failed claims close resources that have not transferred; resources successfully transferred can be cleaned up only by their new owner. Asynchronous restore, persistence, and connection tasks must be cancelled or completed and joined before exit.

Deleting a parent must not invalidate immutable data still needed by a child. Conversely, deleting a child must not reclaim the parent's disk or network resources. Validation should cover both deletion orders, child reads after removal of the parent directory, and FD/storage reclamation across repeated derivation.

## Precise crash-recovery guarantees

Restoring process and file state from a completed durable snapshot does not mean that unsnapshotted RAM is automatically preserved when the host loses power. Caches may be rebuilt; acknowledged committed artifacts and state must be verifiable again through the normal restore path.

Real-Guest validation, nested-host reboot tests, and file/SQLite FULL writes cover some lifecycle failures, but do not replace physical-device power-loss consistency testing.
