# Memory Sharing and Resource Costs

[Chinese version](memory_zh.md)

[Back to overview](README.md)

Memory optimization aims to reduce the physical resources consumed by a deployment, not simply make one process's RSS smaller. The accounting must include host control processes, templates, page cache, private VM pages, and kernel objects. Implementation references are in [Source map S7–S9](source-map.md#s7).

## Fixed costs: from per-instance Go agents to a shared controller

Starting a full Go control process for every instance duplicates the runtime, heap, connection management, parsers, and cache metadata. Across tens or hundreds of instances, this overhead may exceed the private memory needed to execute a few commands inside each instance.

The current path uses a shared controller for the host-side runtime work of multiple instances, reducing duplicate Go processes. Lightweight registration and leases, together with independently owned instance resources, represent the lifecycle. Prepared restore slots, cold starts, and children of live-parent forks all have integration paths. Optimizing only the idle pool would be insufficient if claiming a slot reintroduced a full agent.

```mermaid
flowchart LR
  subgraph Before["Per-instance control runtimes"]
    G1["Go runtime A"] --> V1["VM A"]
    G2["Go runtime B"] --> V2["VM B"]
    G3["Go runtime C"] --> V3["VM C"]
  end
  subgraph After["Shared host control runtime"]
    G["Shared controller"] --> O1["Owner A + cgroup capability"]
    G --> O2["Owner B + cgroup capability"]
    G --> O3["Owner C + cgroup capability"]
    O1 --> W1["VM A"]
    O2 --> W2["VM B"]
    O3 --> W3["VM C"]
  end
```

The shared controller belongs to the trusted host domain. Each instance retains its own identity, authorization configuration, cgroup capability, connections, and cleanup path. Removing an agent process does not remove a VM isolation boundary. A shared-controller failure can affect more instances, however, and that failure scope must be documented.

## Shared read-only metadata and lazily allocated mutable bitmaps

An **immutable presence index** describes which template ranges contain data. Keeping identical indexes on each instance's heap wastes memory. The optional cache reuses verified indexes by content identity through shared read-only mappings. Consumers still validate authoritative inputs and cached content; the cache is not part of snapshot persistence.

The implementation imposes both process mapping and directory budgets. Eviction unlinks files without truncating inodes still mapped by other instances. Consequently, visible directory size does not account for all live mappings. Invalid, corrupt, or over-budget entries fall back to verified heap data.

The **bitmap for a new writable disk** cannot be shared as a writable array. It remains sparse or unallocated until writes require the corresponding structures. The key distinction is between immutable template indexes and private instance changes, avoiding full mutable-bitmap allocation based on logical disk capacity for every empty slot.

## Guest RAM: shared file pages and private writes

```mermaid
flowchart TB
  S["Authenticated durable snapshot"] --> C["Read-only file-backed template"]
  C -->|"MAP_PRIVATE"| A["VM A address space"]
  C -->|"MAP_PRIVATE"| B["VM B address space"]
  C --> P["Shared clean physical pages"]
  A -.->|"Read"| P
  B -.->|"Read"| P
  A -->|"Write fault"| AP["Private dirty pages A"]
  B -->|"Write fault"| BP["Private dirty pages B"]
  AP -.->|"Not visible"| B
  BP -.->|"Not visible"| A
```

This diagram describes file-backed template restoration. Inheriting anonymous private pages during a live-parent fork is a separate path. Both use Linux CoW, but they are not the same operation.

Logical template RAM capacity is not incremental physical memory usage. Sparse holes do not require storing every byte; clean file pages can be shared and reclaimed; writes create private pages for each instance. Therefore, neither “template capacity × instance count” nor an assumption of constant memory under arbitrary writes is a valid estimate.

A useful experimental cost model separates shared control and template working sets, fixed idle-slot costs, each instance's private RAM and disk cache, and kernel or otherwise unclassified costs. This is a decomposition method, not a formula that adds PSS, cgroup usage, and page-cache counters directly. Image count mainly affects the shared artifact working set; instance count and dirty-page fraction mainly affect private growth. Both dimensions require independent scaling measurements.

## Avoid retaining both packed snapshots and expanded templates

Durable artifacts use representations suited to compression, encryption, and transport. Restoration may need a representation suitable for private mapping. Retaining a copy in the packed payload, decoded cache, expanded file, and Guest pages can merely move costs from PSS into page cache.

Two complementary mechanisms address this:

1. For an existing compatible template, maintain a budgeted read-only sparse cache. A persistent disk cache permits clean-page reclamation rather than locking the entire template indefinitely with `mlock`.
2. For authenticated data that can expose file ranges directly, preserve the native file capability and establish private mappings without producing another complete expanded RAM image.

When the persistent cache is enabled, preparation can issue `FADV_DONTNEED` hints for the payload region of an exclusively owned packed source, retaining small metadata regions at its beginning and end. Directory ownership and source identity must be checked. This neither deletes the authoritative snapshot nor guarantees that later reads will not reload those pages. It reduces duplicate residency without weakening durability.

### Cache budgets and leases

- The template cache is rebuildable; the original Snapshot S remains authoritative.
- Cache namespaces are bound to authenticated identity/key scope and source. Plaintext caches cannot be borrowed arbitrarily across tenants.
- Active instances hold leases/FDs. Reclamation skips entries still in use, and files are synchronized before publication.
- The current template cache has a 1 GiB data budget. This is neither a hard limit on total product memory nor a per-instance allocation.
- A miss or insufficient capacity falls back to on-demand restore and must not be reported as a template hit.

An expanded plaintext cache on disk is a separate security boundary. It resides in a controlled, private host directory; encryption of the source snapshot does not imply that the cache file is encrypted. Artifact encryption policy and cache access control must be reviewed separately.

## Generic readahead versus language-specific warmup

The system includes a generic template-residency observation and readahead mechanism. It records ranges of template pages already accessed and supplies bounded readahead hints for later restores. It does not select language files based on Python filenames or commands. Related cache state is released after instance exit according to references and policy.

This can still affect startup measurements and page-cache usage, so configuration and preparation costs must be recorded. “No readahead at all” would be inaccurate. The accurate statement is that application interpreters are not executed in advance and language-specific warmup is not performed. Failed readahead does not change data correctness, and references or budgets must not be bypassed to increase hit rates.

## How to measure memory

| Metric | What it shows | What it does not show |
| --- | --- | --- |
| Total product-process PSS | Process memory with shared pages charged proportionally | All unmapped page cache and kernel costs |
| Product cgroup `memory.current` | Combined memory charged to the selected ownership scope | An equal physical-memory split for pages shared across cgroups |
| `memory.stat` anon/file/kernel | Changes in the composition of charged memory | The file counter is not the entire host page cache |
| Resident template-file pages | Data actually warm before the request | Logical capacity or an independently additive memory increment |
| Growth from 0→1→10→25→50 instances | Fixed, shared, and per-instance costs | A constant per-instance cost under arbitrary workloads |

PSS, file-page residency, and current cgroup memory overlap and must not be summed directly. Report idle services/reserve pools, running instances, and state after actual dirtying together. Also check whether cache usage and FD counts accumulate over repeated cycles.
