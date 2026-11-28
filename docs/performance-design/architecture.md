# Architecture and Three Creation Paths

[Chinese version](architecture_zh.md)

[Back to overview](README.md)

The control plane manages instance identity, admission, and resource ownership. The runtime coordinates the VM, Guest, and persistent data. Arrows in the diagrams represent dependencies or data flow, not proportional execution time. Implementation entry points are listed in [Source map S1–S4](source-map.md#s1).

## Components and data flow

```mermaid
flowchart TB
  Client["Client / E2B-compatible SDK"] -->|"Create / restore / fork"| Conductor["Orchestrator: Conductor"]
  Client -->|"Exec / files / ports"| Proxy["Orchestrator: Proxy"]
  Conductor --> DB["Durable instance and lease state"]
  Conductor --> Pool["Generic runner pool"]
  Pool --> Shared["Shared VM controller"]
  Shared --> Runtime["Sandboxer runtime: per-instance ownership"]
  Runtime --> VMM["Cloud Hypervisor + KVM"]
  VMM --> Guest["Guest kernel + executor + envd"]
  Proxy -->|"Authorized instance route"| Guest
  Runtime --> Disk["Native persistent CoW disk backend"]
  Runtime --> Memory["Private RAM mapping / UFFD handler"]
  Disk --> Data["Accelerator: authenticated sparse sources"]
  Memory --> Data
  Data --> Local["Local artifacts / disposable decoded cache"]
  Data --> Remote["Manifest + chunks / cache / durable store"]
  Conductor --> Connector["Connector: exclusive network lease"]
  Connector --> VMM
```

`orchestrator` handles admission, instance and pool state, and routing; `sandboxer` manages VMs, disks, memory, and lifecycle; `accelerator` provides artifact representation and access; `connector` supplies network leases and TAP handoff; and `guest-runtime` delivers the kernel, Guest executor, Envd, and related components.

The shared controller shares host processes and runtime infrastructure, not the Guest kernel. Each sandbox still has its own VM, Guest identity, private RAM writes, writable disk head, and lifecycle.

## Keep the three paths distinct

| Path | Input state | What can be prepared in advance | What must finish for the request |
| --- | --- | --- | --- |
| Create from an image | OCI image and configuration; optionally, a registered idle image template | Image import, template preparation, artifact authentication, generic KVM/vCPUs, and empty disk branches | Admission, selection and rebinding, restore, identity renewal, initialization confirmation, and state publication |
| Restore a persistent snapshot | Snapshot S, Sandbox E, and their reference graph | Reusable template baselines, data caches, and compatible restore slots | Authenticate the current snapshot, restore deltas and device state, restore disks, and obtain Guest confirmation |
| Fork a running parent sandbox | Current memory, CPU, device, process, and filesystem state | Generic host resources and some disk preparation | Freeze a consistent view, perform a safe host fork, rebuild child KVM/devices, isolate identities, and resume parent and child |

An image template recreates the state captured when the template was saved. A live-parent fork inherits the parent's current state. Replacing the parent with a template is not an optimization of live-parent fork.

The fast catalog path may not apply to a new image, custom environment or workspace, or mismatched devices or VM shape. Ordinary cold creation and restore paths remain available; measurements must distinguish fast-path hits from fallbacks.

## Four layers of preparation

```mermaid
flowchart LR
  subgraph Artifacts["Reusable artifacts: image-dependent"]
    A["Image A catalog"]
    B["Image B catalog"]
    C["Snapshot parent data"]
  end
  subgraph Slots["One compatible VM pool: image-independent"]
    S1["Slot 1: KVM + vCPUs"]
    S2["Slot 2: KVM + vCPUs"]
    SN["Slot N: KVM + vCPUs"]
  end
  A -.->|"Stage authenticated materials"| S1
  B -.->|"Stage authenticated materials"| S1
  C -.->|"Reuse read-only backing"| S2
  S1 -->|"Claim with Image B"| R1["Sandbox B: private RAM and disk writes"]
  S2 -->|"Claim with Image A"| R2["Sandbox A: private RAM and disk writes"]
  R1 -.->|"Vacancy triggers refill"| SN
```

1. **Image and template artifacts:** each compatible image may have its own catalog record, idle-state snapshot, and data dependencies.
2. **Rebuildable caches:** authenticated data is converted into a representation suitable for reading or private mapping, subject to budgets and reclamation policies.
3. **Generic slots:** pre-created KVM/vCPUs, control infrastructure, and network resources that have not executed tenant workloads. A restore slot is not a VM that has already run Python.
4. **Restore materials within a slot:** configuration and never-written disk branches can be staged for several registered catalogs. This cost grows with catalog count, but does not create a separate VM pool for each image.

Decoupling VM pool size from image count therefore does not make metadata, caching, or preparation costs independent of image count.

## API acceptance, system state, and user-visible usability

```mermaid
sequenceDiagram
  participant C as Client
  participant O as Conductor
  participant P as Proxy
  participant R as Runtime
  participant G as Guest
  C->>O: Create request
  O->>O: Persist starting state and route ownership
  O->>P: Publish route and await required ACK
  O-->>C: Accepted sandbox identity
  O->>R: Assign slot and restore
  C->>P: First exec request
  P->>P: Wait for authorized instance readiness
  R->>G: Resume, renew identity, initialize
  G-->>R: Required ACKs
  R-->>O: Runtime completion
  O->>P: Publish usable route/state
  P->>G: Execute requested command
  G-->>C: Native Ready marker
  G->>G: Launch a fresh interpreter
  G-->>C: Random print marker
```

The API may accept a request before restoration finishes. API response time is not startup completion time. Client-observed Ready and print markers, internal `running` state, restore acknowledgments, and Envd initialization each have distinct completion boundaries.

## Authoritative and derived data

Snapshot S describes memory and VM state and references the disk/filesystem state in Sandbox E. The underlying data may use local artifacts or Manifest/chunk storage. A cache is not a new authoritative store: committed artifacts must be sufficient to rebuild it if it is lost.

Remote restore also does not imply that every byte travels over the network from object storage. Manifest/chunk defines the organization and access path; chunks may be served from local RocksDB, the host page cache, or the backing store. The path and the actual data source must be recorded separately.

See [startup](startup.md) for the performance-critical path, and [memory](memory.md) and [restore](restore.md) for the relationship between backing artifacts and RAM.
