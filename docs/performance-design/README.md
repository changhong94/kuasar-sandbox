# Performance Design for VM-Isolated Sandboxes: Technical Overview

[Chinese version](README_zh.md)

The system combines generic resource preparation, reuse of authenticated artifacts, read-only data sharing, and incremental persistence to shorten sandbox startup, reduce runtime memory, and limit snapshot storage usage.

## Technical topics

| Document | Core question |
| --- | --- |
| [Architecture and creation paths](architecture.md) | How do the control plane, VM, Guest, and storage cooperate? How do image creation, snapshot restore, and live-parent fork differ? |
| [Generic pools and the startup critical path](startup.md) | Which work can be prepared ahead of time or run in parallel, and which duplicate operations can be eliminated? |
| [Memory sharing and resource costs](memory.md) | How can per-instance overhead be reduced without retaining duplicate copies in packed sources, decoded caches, and VM RAM? |
| [Persistent disks and snapshot representation](storage.md) | How can disk parents be shared and write amplification and snapshot redundancy reduced while preserving durability? |
| [Local and on-demand restore](restore.md) | How does authenticated durable data become runnable RAM? Where does remote restore spend time, and how can repeated reads be eliminated? |
| [Safety, lifecycle, and live-parent derivation](lifecycle.md) | Who owns shared resources? How are identity renewal, cancellation, crashes, and independent deletion handled? |
| [Performance validation and ablation experiments](evaluation.md) | How can time and resource costs be decomposed and the benefits of individual mechanisms verified? |
| [Source map](source-map.md) | Which code, tests, and commits implement each mechanism? |

## Five performance themes

| Theme | Techniques | Main benefit | Costs that must be accounted for |
| --- | --- | --- | --- |
| Prepare generic execution resources | Pre-created KVM/vCPUs; image artifact catalogs; single-use restore plans; pre-created durable CoW writers; immediate shared-pool refill | Shorter claim-to-execution path and support for creation bursts | Image template construction, initial cache population, reserve slots, and refill |
| Shorten control and restore dependencies | Retain authentication results; remove speculative reads whose results cannot be reused; prepare disks in parallel; overlap the handshake after submitting resume; reduce duplicate RPCs and polling | Less serial waiting and lower tail latency | Concurrent tasks require cancellation, ownership, and a final join |
| Share read-only data and allocate private state on demand | Shared Go controller; shared read-only indexes; lazily allocated disk bitmaps; file-backed private RAM; bounded caches | Lower fixed memory cost per instance and fewer template copies | Shared-controller failure scope, cache capacity, and private-page growth after writes |
| Reduce durable state and write amplification | Native disk CoW/checkpoints; retained immutable backing artifacts; memory-to-baseline comparison; sparse zero semantics; coalesced transactional metadata writes; on-demand redo reservation | Less snapshot space, save I/O, and incremental runtime disk usage | Parent references, encryption verification, commit ordering, and reclamation constraints |
| Select restore paths by data representation | Direct private mapping of authenticated files; native UFFD for missing pages; bounded parallel reads of small deltas; separate accounting for cache reads, decoding, and installation | Avoid full materialization, repeated decoding, and per-page round trips | Security of local plaintext caches, fault latency, source lifetime, and memory budgets |

```mermaid
flowchart LR
  Goal["Efficient VM-isolated<br/>sandboxes"] --> Latency["Low startup latency"]
  Goal --> Memory["Low runtime memory"]
  Goal --> Storage["Compact durable state"]
  Latency --> Pool["Generic KVM slots<br/>Staged artifacts"]
  Latency --> Parallel["Remove duplicates<br/>Bounded parallel I/O"]
  Memory --> Shared["Shared controller<br/>Immutable indexes"]
  Memory --> Private["Read-only backing<br/>Private CoW pages"]
  Storage --> Sparse["Sparse deltas<br/>Retained disk parents"]
  Storage --> IO["Batched metadata writes<br/>On-demand redo reservation"]
  Guard["Authorization + durability<br/>Ownership barriers"] --- Goal
```

## Common optimization principles

First, **retain reusable results instead of proving, generating, or opening them again for every consumer**. A single authenticated artifact read can supply shape checks, restore metadata, and disk preparation. Ownership of a synchronized, never-written CoW writer can be transferred without reopening and rescanning it at claim time.

Second, **share only state that instances cannot modify**. Indexes, template files, and the host control runtime can be shared; Guest writes, writable disk heads, identities, and connections remain private to each instance. Sharing does not mean allowing two VMs to write the same RAM backing.

Third, **change where waits occur and which operations depend on one another without removing completion requirements**. Disk persistence can overlap paused device restoration, for example, but must succeed before vCPUs are released. A create API response does not by itself mean that the sandbox can execute commands.

Fourth, **reduce the amount of work before increasing concurrency**. Eliminate repeated decryption, discarded data that must be read again, and many small writes first. Then overlap genuinely independent I/O with bounded concurrency. Larger caches and GC tuning do not fix duplicated work.

## Foundational mechanisms and cross-layer optimization

The system builds on KVM, Linux CoW, userfaultfd, content addressing, encryption, sparse files, and Kuasar's Manifest/Store/Cache architecture. Cross-layer work focuses on separating generic prepared resources from identity-bound artifacts, reusing authenticated data across stages, and reducing fixed memory, disk, and control-plane costs.

Together, these mechanisms must preserve authorization scope, private-write isolation, persistence ordering, and resource ownership. Optimizing one component therefore requires checking whether it adds work elsewhere.

## Paths and applicability

- Image creation, persistent snapshot restore, and derivation from a running parent use different sources of state and are not interchangeable.
- A pause-and-save operation completes when persistence completes. Freezing memory or returning a snapshot identifier does not mean that saving has finished.
- A generic pool does not make preparation unnecessary for an arbitrary new image. Image import, compatible templates, and authenticated artifacts still have costs; incompatible requests use the ordinary path.
- Direct RAM fork does not require a full RAM image. Explicit snapshot saving may serialize memory, and caches may contain expanded representations. The claim “no memory.img” cannot be applied indiscriminately to every path.
