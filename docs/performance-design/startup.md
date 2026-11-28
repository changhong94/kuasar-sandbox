# Generic Pools and the Startup Critical Path

[Chinese version](startup_zh.md)

[Back to overview](README.md)

The objective is to deliver the result of a real command to the client sooner, rather than merely returning “creation accepted” earlier. Relevant implementations are listed in [Source map S2–S6](source-map.md#s2).

## Pre-create KVM/vCPUs rather than running a VM for each image

A restore slot calls the modified Cloud Hypervisor `vmm.prepare` API to pre-create a KVM VM and vCPUs of a compatible shape. After claim, `vm.restore` consumes these objects, which have never executed tenant workloads, and installs the selected state. This removes KVM creation and basic initialization from the claim path; it does not run the application interpreter in advance.

Applicability depends on the CPU profile, device and memory shape, restore mode, and artifact compatibility. Without a match, the ordinary path is used. Verifying reuse requires checking the CH PID, preparation acknowledgment, and restore logs together. Setting `prepared_restore` alone does not prove that reuse occurred; trace KVM creation ioctls when necessary.

### Generality includes OCI configuration semantics

Image import and startup configuration must work beyond a single Python image. Native image-configuration projection preserves the merge semantics of ENV, WORKDIR, USER, ENTRYPOINT, and CMD. Explicit runtime arguments can override image defaults. The placeholder used for an idle template does not launch the image's application; the actual request triggers command execution.

Fast matching against an image-template catalog has compatibility limits. Custom environments, workspaces, or other mismatches retain the ordinary creation path instead of silently ignoring user configuration. This boundary matters when describing how multiple images share one VM pool. See [image configuration and catalog selection](source-map.md#s2).

## Turn reusable artifacts into a single-use claim plan

| Stage | Work performed | Why claim-time checks cannot all be removed |
| --- | --- | --- |
| Catalog preparation | Verify the image/template, source version, and access credentials; bind source and configuration | A later request may belong to another tenant or use revoked authorization |
| Slot preparation | Read authenticated artifacts, parse topology, prepare configuration rewrites, and create empty persistent disk branches | Materials may correspond to several catalogs and must not be selected incorrectly |
| Before slot readiness | Synchronize files and directories; retain open writers and read-only sources; publish claimable state | An unsynchronized empty branch must not be handed to a user |
| Claim | Verify identity, content/version, device graph, and single-use consumption; persist ownership | Earlier preparation does not confer permanent authorization |
| Restore | Transfer open backends and materials; complete the remaining restore barriers | Unfinished asynchronous work must not escape the instance lifecycle |

Configuration files cannot be validated only by inode, size, or mtime. Claim still checks critical bytes and versions, rejecting same-size tampering and source replacement. The successful path reuses completed computation and open resources; it does not bypass authentication.

## Duplicate work eliminated directly

- One authenticated cache read supplies shape information, source version, and restore materials, avoiding independent reads and decryptions by each consumer.
- An already-open empty CoW writer is transferred, avoiding reopening and recovery scans at claim time. Failure closes it according to ownership.
- Verified memory/disk sources and resolved references are retained instead of being discarded across RPCs and reconstructed.
- `Sandbox E` source hints are read early only for Bundles whose scope can be reused safely. The older non-Bundle path no longer decrypts speculatively and then discards and rereads the result because the authentication scope differs.
- For an exclusively owned pre-created VM, a synchronous `vm.restore(resume=false)` acknowledgment already confirms restoration to the paused state. Redundant `vm.info` polling for that same fact is removed; other restore paths retain their required confirmation.

The last optimization requires an exclusive slot, a matching request, and a trusted acknowledgment. It does not imply that arbitrary asynchronous APIs need no completion checks.

## Concurrency must follow dependencies

```mermaid
flowchart TB
  A["Admit and bind request"] --> B["Validate staged material"]
  B --> D["Disk retention and persistence"]
  B --> V["Restore KVM and devices: paused"]
  D --> J["Join before vCPU release"]
  V --> J
  J --> S["Submit complete vm.resume request"]
  S --> H["Guest connection and identity ACK"]
  S --> R["Wait for resume response"]
  H --> F["Join required results"]
  R --> F
  F --> E["Envd init / MUX / route readiness"]
  E --> C["Publish running state"]
```

Disk retention and persistence can overlap restoration of the paused VM. However, `resumeAndConnect` waits for persistence to succeed before submitting the complete resume request. Only then can waiting for the resume response overlap Guest connection establishment. Connection establishment does not begin speculatively before the restore/resume request has been submitted.

If either path fails, the other must be cancelled and joined, connections closed, and success publication prevented. Moving blocking work into the background without a join is not a valid optimization.

## Guest connection and the first command

After Guest restoration, identity renewal, necessary network cleanup, MUX setup, and Envd initialization still have to finish. This stage is more than a vsock connection: it may include first-touch faults on snapshot data, service initialization, and control-plane state waits.

Implemented reductions include:

- With a supported Guest ABI and configuration, the existing restore handshake carries Envd initialization, which executes `/init` inside the Guest and acknowledges only actual success. Older snapshots fall back to the original initialization path.
- A bounded spare transport is retained for raw forwarding connections. It executes no user request or interpreter; pause, cancellation, and generation changes invalidate stale connections.
- Shared host control reduces process launches and serial RPCs while correctly propagating authorization and runtime identity.

These mechanisms reduce initialization and transport costs. They do not remove Python, Node.js, or Ruby interpreter startup, or produce results by launching an interpreter early.

## Refill and burst creation

A reserve of 64 slots is prepared inventory, not a limit of 64 running instances. Once claimed, a running instance has separate ownership. A vacancy immediately schedules refill, without an artificial one-second cooldown.

```mermaid
stateDiagram-v2
  state Split <<fork>>
  [*] --> Preparing
  Preparing --> ReadySlot: Required preparation completed
  ReadySlot --> Claimed: Durable one-shot assignment
  Claimed --> Split
  Split --> ActiveSandbox: Restore and readiness barriers
  Split --> RefillQueued: Reserve vacancy
  RefillQueued --> Preparing: Worker available
  ActiveSandbox --> Deleted: Independent teardown
  Preparing --> Failed: Preparation failure
  Claimed --> Failed: Restore failure
  Failed --> RefillQueued: Cleanup completed
```

The active instance and the refill job in the diagram have separate lifecycles after claim. Refill is still constrained by worker, CPU, disk, memory, and admission budgets. No fixed delay does not mean unlimited concurrency.

More concurrency is not necessarily faster. Simultaneous preparation competes for authenticated reads, synchronous I/O, scheduling, and the shared controller. The current formal pool configuration uses 64 slots and 8 preparation/refill workers. Optimization must consider total pool preparation time, single-slot tails, and time to complete all 256 requests together.

The shared listener has another essential completion condition: a process having started does not mean its Unix socket accepts connections. An explicit listener-ready notification prevents `ENOENT`, retries, and registration backlogs from being mistaken for normal preparation work.

## Costs and further investigation

The fast path still pays for catalog preparation, cache construction, open disk branches, and reserve slots. Staging materials for several catalogs increases FD and storage usage. Record catalog count, hit rate, and fallback rate alongside warm-start latency.

Useful ablations disable KVM reuse, prepared-material reuse, or dependency-constrained overlap individually, comparing request-to-Ready/print latency, preparation cost, and total memory. Attribute a benefit to one mechanism only when that difference is controlled independently.
