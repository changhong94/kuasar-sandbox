# Persistent Disks and Snapshot Representation

[Chinese version](storage_zh.md)

[Back to overview](README.md)

Persistent disks and pause-and-save use Kuasar's native disk CoW, checkpoint, and artifact mechanisms. Immutable parents are shared while each instance retains independent writable state. See [Source map S10–S13](source-map.md#s10) for implementation entry points.

## Immutable parents and independent writable heads

```mermaid
flowchart TB
  Image["Immutable image layers"] --> Base["Retained checkpoint / disk graph"]
  Base --> HeadA["Writable head A"]
  Base --> HeadB["Writable head B"]
  HeadA --> A["Sandbox A"]
  HeadB --> B["Sandbox B"]
  HeadA --> CPA["Pinned checkpoint A"]
  CPA --> Next["New writable generation A"]
  Base -.->|"Retain while referenced"| GC["Reference-aware reclamation"]
  CPA -.->|"Release after durable handoff"| GC
```

Reads check an instance's own changes before consulting its parent. Writes go to its own writable head. Creating a child does not require materializing every unchanged image byte, and parent and child must never write the same change file concurrently.

During live derivation, a disk barrier fixes a checkpoint that can be retained. For immutable backing artifacts on the same filesystem with matching identity and codec policy, retaining the inode through an independent path avoids re-encoding or hashing the entire already-admitted artifact. New changes still use normal publication. An active writable DIFF must never be shared as an immutable parent through a hard link.

Cross-filesystem operations, incompatible formats, or graph-depth normalization still use ordinary publication or merge fallbacks. This mechanism therefore does not imply constant-cost fork across unlimited generations.

## Reduce the work performed by disk commits

Optimizations in the native versioned diffstore operate within transactions:

- Update bitmaps and descriptors in batches, reducing repeated reads, copies, verification, and writes of the same metadata page.
- Coalesce contiguous data/index writes to avoid many small system calls.
- Distinguish newly created, still-unreachable transaction pages from existing pages. Fresh pages no longer receive the redundant redo images required for existing pages.
- Reserve redo space on demand rather than allocating its maximum range for every new writable disk.
- Check capacity and redo budgets before transaction changes become visible. Insufficient capacity must not leave partially visible structures.

```mermaid
flowchart TB
  Build["Build private transaction changes"] --> Reserve["Check capacity and reserve redo"]
  Reserve --> Data["Write payload and fresh unreachable pages"]
  Data --> Redo["Write redo for existing metadata"]
  Redo --> Commit["Commit protected transaction"]
  Commit --> Apply["Apply metadata and clear redo"]
  Apply --> Flush["Required durable flush / checkpoint barrier"]
  Flush --> Publish["Acknowledge durable state"]
```

The diagram shows commit dependencies; it does not imply one fsync per arrow. The implementation determines individual writes, direct-I/O constraints, and Guest FLUSH/checkpoint barriers. Optimizations preserve transaction recovery order and final durability requirements. Enqueueing a commit in memory is not durable completion.

## Snapshot S, Sandbox E, and local versus remote

Snapshot S contains VM configuration, device/CPU state, and a memory view, and references the corresponding Sandbox E. E retains disk/filesystem state and dependencies. `local` and `remote` select artifact persistence paths through configuration; they are not labels changed ad hoc by the benchmark.

```mermaid
flowchart TB
  Frozen["Consistent paused state"] --> E["Sandbox E: disk graph"]
  Frozen --> S["Snapshot S: VM state + sparse RAM"]
  S -->|"Reference"| E
  S --> Sink["Configured publication sink"]
  E --> Sink
  Sink --> Local["Local immutable artifacts / bundles"]
  Sink --> Chunk["Chunking + configured encoding / encryption"]
  Chunk --> Store["Durable chunks and manifest"]
  Store --> Cache["RocksDB / other configured caches"]
```

Remote persistence continues to use the existing Manifest/chunk, deduplication, encoding/encryption, and storage contracts. It does not introduce a separate final snapshot directory that bypasses these mechanisms. Cache location and final storage location are also distinct concepts.

Content reuse is constrained by content identity, encoding policy, keys, and authorization domains. Unconditional global deduplication across all tenants and encrypted data cannot be assumed.

## Memory snapshots encode only the changes that must be represented

When the baseline is reliably retained, frozen memory can be compared with it. Identical pages remain inherited, changed bytes become new data, and pages that have become zero receive explicit zero records. Comparing larger ranges first and subdividing only on differences avoids an expensive path for every page. An existing authenticated baseline can be borrowed without materializing a second full plaintext RAM image just for comparison.

Three representations must remain distinct:

| Representation | Meaning in a layered view |
| --- | --- |
| Data | This layer supplies the bytes |
| Hole | This layer supplies no bytes; lookup may continue into the parent |
| Zero | This layer explicitly overrides the range with zeros; lookup must not fall back to old parent data |

Pages that must be represented as zero after deletion, release, or balloon reclamation cannot restore old parent contents simply because they resemble holes. Memory capacity, residency, dirty bitmaps, and bytes actually saved are different metrics.

## Bridge small zero ranges to reduce chunk fragmentation

Many alternating small data regions and holes interrupt the chunk stream, producing numerous short reads and decode operations. Current standalone private capture represents small, known-zero ranges explicitly so that the chunker can process a continuous stream. The limits are 64 KiB per range and 4 MiB of total bridging. Larger holes remain sparse.

```mermaid
flowchart LR
  subgraph Sparse["Before: fragmented chunk segments"]
    D1["Data"] --- H1["Small known-zero hole"] --- D2["Data"]
  end
  subgraph Bounded["After: bounded zero bridging"]
    D3["Data"] --- Z["Explicit zero"] --- D4["Data"]
  end
  Sparse -->|"Preserve logical bytes"| Bounded
  Bounded --> Chunk["Fewer segment boundaries"]
```

This does not fill arbitrary unloaded memory or run the application early. Zeros are synthesized from frozen, known logical state; with a parent layer, zero-override semantics always take precedence. Bridging may increase the explicit decoded data volume, so it requires a budget. Lower Ready latency alone does not justify ignoring higher memory use.

## Saving, publication, and cleanup

The save path distinguishes frozen-memory capture, baseline comparison, encoding, writeback, final synchronization, publication, and checkpoint cleanup. Writeback hints can start I/O earlier, but final synchronization is still required. Source pins cannot be released before the new references are durably safe.

Deleting an instance removes only writable state and references it owns. Immutable backing artifacts, checkpoints, and sources still used by other instances or readers must remain valid. Reclamation requires reference/lease checks; deleting old layers prematurely is not a valid way to report lower disk usage.

## What storage measurements should ask

Record logical length, allocated blocks, physical extents counted without duplication, and the prepared-snapshot baseline. Measure two instances writing identical content separately from two instances writing different content. Shared parents must not be double-counted, and caches or temporary files must not be omitted.

Further investigation can decompose data and metadata write amplification, synchronization count and duration, checkpoint count, and graph depth. End-to-end time for a 32 MiB write includes command handling, the Guest filesystem, and the synchronization chain, not only device write time.
