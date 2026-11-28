# Local and On-Demand Restore: From Durable Data to Runnable RAM

[Chinese version](restore_zh.md)

[Back to overview](README.md)

The central objective is to reuse existing authenticated representations and reduce duplicated reads and decoding, rather than introduce a new memory-population mechanism for each snapshot. Implementation entry points are in [Source map S14–S17](source-map.md#s14).

## Three data representations, three paths

```mermaid
flowchart TB
  S["Authenticate Snapshot S and dependency scope"] --> L["Resolve final layered sparse view"]
  L --> File["Authenticated local file ranges"]
  L --> Delta["Small bounded missing delta"]
  L --> Missing["General missing data"]
  File --> Map["Read-only FD handoff + MAP_PRIVATE"]
  Delta --> Read["Bounded verified reads"]
  Read --> Install["Install private delta before guest consumers"]
  Missing --> UFFD["Native UFFD fault path"]
  Map --> RAM["Per-VM private RAM"]
  Install --> RAM
  UFFD --> RAM
```

The path is selected by the capabilities of the actual data. Not all remote data is directly mappable, and not every restore requires copying pages through UFFD. The final layered view must first be resolved correctly. An unread remote upper layer cannot be replaced with an older local parent.

Direct initialization of a small delta currently applies only when both missing data and local mappings meet page-alignment requirements and total missing data is at most 16 MiB. That limit constrains applicability. The 64 KiB payload buffer used for transfer processing is a separate budget. Larger or incompatible missing ranges retain the general on-demand path.

## Directly map authenticated local ranges

The `LocalFileRange` capability passes a read-only FD and physical offset from an authenticated source to the restore layer. A private-mapping plan validates read-only access, ranges, logical RAM layout, and reference lifetime, then transfers FDs to CH over a Unix socket.

This avoids decoding/copying another complete memory file from the same backing artifact and then copying it into Guest RAM. Non-local ranges not yet available remain marked missing; explicit zero ranges are handled separately from Data.

Retaining FDs and source leases until the VM/readers finish is part of correctness. Renaming or unlinking a path must not redirect an existing mapping to another inode, and cache reclamation must not truncate active mappings.

## Reuse native UFFD for actual page faults

```mermaid
sequenceDiagram
  participant VM as Guest / KVM
  participant U as UFFD handler
  participant V as Layered source
  participant F as Authenticated fetcher
  participant C as Cache / store
  VM->>U: Missing page event
  U->>U: Validate address, ownership and generation
  U->>V: Resolve required logical range
  V->>F: Read required chunk or file range
  F->>C: Get encoded payload
  C-->>F: Payload with source accounting
  F->>F: Verify, decrypt and decode
  F-->>U: Verified logical bytes
  U->>U: Recheck page lifecycle and install
  U-->>VM: Fault resolved
```

The path preserves Kuasar's authenticated-source, sparse-view, and fault-installation semantics. Urgent pages are satisfied first. Reusable chunk windows avoid rereading and decoding the same chunk for adjacent pages. Nonessential tail work is only a bounded attempt and must not block correct restoration of required pages.

Installation also handles REMOVE/UNMAP, cancellation, partial progress, and pages already installed. A valid destination when a read begins may no longer accept those bytes when I/O completes. Its lifecycle must be checked again; failures cannot be disguised by supplying zeros.

## Establish whether work is actually duplicated

Repeated log entries for a source do not necessarily mean that the same bytes are decoded repeatedly. They may represent different chunks or ranges, waiting for the same population operation, or required security checks. Record request/run identity, chunk identity, logical range, bytes read, decode count, installed bytes, and thread/stage timing, while accounting for logging overhead.

Implemented fixes include:

- Route general private-RAM faults through the existing native handler while retaining reusable chunk-window support.
- Pass through local read-only range capabilities instead of losing them in an intermediate layer and falling back to reads/copies.
- Avoid speculative source reads whose authentication scope cannot be reused.
- Preserve layered override semantics rather than mistaking missing new data for reusable old data.

These changes reduce actual operation counts and improve handoff. They differ from increasing cache capacity, tuning GC, or warming an interpreter in advance.

## Latest fix: bounded parallel reads of small deltas

In the latest targeted Python remote test, memory initialization read 611 distinct authenticated chunks. Those reads cannot simply be classified as duplicates. The serial path accumulated cache GET waits and verification/decode time.

`writePrivateDelta` now uses 4 workers for non-overlapping ranges within a batch, reusing the original payload buffer of 64 KiB in total. Each batch registers only a bounded number of jobs. Once all reads finish, results are sent in the established wire order. Failure cancels and joins the workers. CH does not register the RAM for Guest consumption until the complete delta has been installed.

```mermaid
flowchart LR
  Plan["Resolve bounded batch"] --> W1["Read worker 1"]
  Plan --> W2["Read worker 2"]
  Plan --> W3["Read worker 3"]
  Plan --> W4["Read worker 4"]
  W1 --> Join["Join + check every read"]
  W2 --> Join
  W3 --> Join
  W4 --> Join
  Join --> Wire["Emit in logical wire order"]
  Wire --> CH["CH installs complete delta"]
  Buffer["One 64 KiB payload buffer"] -.-> W1
  Buffer -.-> W2
  Buffer -.-> W3
  Buffer -.-> W4
```

An unchanged payload-buffer size does not imply theoretically zero additional memory. Workers have stacks and bookkeeping, and sources may maintain decoding state internally. Total-memory observations are required; counting only the buffer is insufficient.

In a controlled comparison using the same persistent snapshot and 50 trials per condition, median Ready fell from 92.00 ms to 68.31 ms, Python print from 116.35 ms to 92.64 ms, and the inline-delta stage from 43.27 ms to 18.47 ms. See [measurement](evaluation.md#verified-results) for evidence scope and maxima. This is not a new full benchmark, nor evidence that every remote snapshot will benefit equally.

## Source accounting matters more than an “in-memory hit” label

Remote restore uses the Manifest/chunk path. A normal RocksDB block-cache hit does not prove that the entire chunk payload came from memory. Accounting for actual payload bytes returned from memory, file, unknown, or origin sources is more informative.

A file read may hit the host page cache and does not necessarily cause physical-device I/O. Process `read_bytes` may include metadata and background activity, so it cannot directly serve as the denominator for chunk-source percentages. Repeatedly returned payloads should be counted repeatedly to expose the cost of the actual data path.

## Further investigation

Decompose restore time into source resolution, authentication/decoding, page installation, KVM/devices, Guest initialization, and the first command. Measure each storage/cache state separately. Local sharing from a warm template must not be presented as the benefit of cold restoration from remote object storage.
