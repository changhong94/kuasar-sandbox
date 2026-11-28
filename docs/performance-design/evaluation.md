# Performance Validation and Ablation Experiments

[Chinese version](evaluation_zh.md)

[Back to overview](README.md)

Performance validation must measure the request critical path, preparation costs, and resource usage together, using controlled comparisons to distinguish the benefit of each mechanism. Results from different builds or conditions should be reported separately.

## Define timing boundaries first

```mermaid
sequenceDiagram
  participant C as Client clock
  participant A as Create API
  participant R as Runtime
  participant G as Guest
  Note over C,G: Template and reserve preparation are reported separately
  C->>A: T0: send create or restore request
  A-->>C: T1: API response
  C->>G: Submit first command through proxy
  R->>R: Complete required restore barriers
  R->>G: Guest becomes executable
  G-->>C: T2: native Ready marker received
  G->>G: Start interpreter and execute print
  G-->>C: T3: random print marker received
  Note over C,G: API = T1 minus T0<br/>Ready = T2 minus T0<br/>print = T3 minus T0
```

- **API response:** the control plane has accepted/responded to the request; runtime work may still be incomplete.
- **Ready:** the client receives a shell marker before interpreter startup, proving that the specified command path is executable. It does not certify every application or port as healthy.
- **print:** the client receives a random marker from a newly started interpreter, including interpreter startup time.
- **Save:** from issuing the save request to confirmation of durable completion. Pause duration is measured separately from actual pause/resume ACKs.
- **Refill:** distinguish single-slot execution, queueing, full-pool recovery, and waiting for the pool to refill after deletion acknowledgment.

In-thread spans, cross-thread waits, and client-observed end-to-end time should reconcile. A sum of medians is not the end-to-end median, and stage P95s cannot be added to obtain total P95. A timeline should represent one real request rather than a concatenation of unrelated percentiles.

## Fixed conditions and preparation costs

The default startup comparison uses a pinned image digest, the same command, and persistent disks. One warmup run is excluded from the 50 formal samples; interpreters are not executed in advance. Regular full-pool testing uses 20 rounds, 64 slots, and 8 preparation/refill workers. Targeted experiments may combine multiple groups and must state their sample count.

Report image pull/import, template construction, initial cache population, readahead policy, idle-pool resources, and refill costs separately. Templates may exist per image, but the VM pool must not be replaced with per-image pools that already run the interpreter.

Both local warm and local cold start from an existing local snapshot; they differ in the target files' host page-cache residency before the request. Remote uses Manifest/chunk and reports cache/backing-store state. Cache temperature must not silently include a difference in slot availability.

<a id="verified-results"></a>
## Representative verified evidence

| Evidence group | Scope | Representative result | Supported conclusion |
| --- | --- | --- | --- |
| E1: 20261127 comprehensive measurements | Host 113; 50 trials per startup group, 20 full-pool rounds | Median Python Ready 39.78 ms and print 67.80 ms; PSS at 50 running instances 950.36 MiB; storage growth after saving two instances with identical content 162.86 MiB | Overall system costs, not the isolated effect of one optimization |
| E2: slot-preparation comparison | Controlled before/after comparison on the same host, 40 full-pool rounds each | Single-slot median 84.17→71.05 ms and maximum 228.65→197.31 ms; full-pool median 919.84→775.78 ms | The combined preparation-path changes reduced the median and observed maximum |
| E2: startup and burst regression checks | 50 Python trials; 3 batches of 256 requests per condition | Ready 39.92/43.91 ms and print 67.92/74.05 ms (median/maximum); all 256 complete in 2.481/2.494 seconds | These preparation changes did not show a regression in startup or total burst completion time |
| E3: remote small-delta read comparison | Same host and durable snapshot; 50 trials before and after | Ready 92.00/96.84→68.31/72.41 ms; Python print 116.35/121.16→92.64/97.29 ms | Bounded concurrency reduced actual read waiting in this workload |
| E3: stage breakdown | Same batch as the previous row | Inline-delta stage median 43.27→18.47 ms and maximum 46.53→20.63 ms | The change occurred in the identified stage, rather than merely shifting the API response boundary |

Data index: E1 is `fork2-separated-113/comparison.json`; E2 is `slot-final-comparison.json` in the same directory; E3 is `remote-tail-113-20261127/comparison.json`.

E3 uses image digest `sha256:2fe5997d249a808b8eeea52c58a1dbffbba28754dc11699ef5c029f2d818ce79`. The command emits the native Ready marker first, then launches a fresh `/usr/local/bin/python3` to print a random marker.

The historical 375.12 ms anomaly did not recur when E3 retested the unmodified baseline. The entire 375→97 ms difference therefore cannot be attributed to the new fix. E3 also did not remeasure every language or memory at 50 running instances. Its limited paired memory observations support only that validation scope, not a full-scale memory claim.

Reproduction requires the matching source, build, configuration, and source data for the relevant batch. See the [source map](source-map.md) for implementation entry points.

## Correctness before speed

Validation covers inherited parent/child state, independent synchronized writes, encrypted-artifact restore, rejection of incorrect keys, rejection of reuse after source replacement, both deletion orders, cancellation completion, cleanup after failed restore, and FD/cache usage that does not accumulate across cycles.

First-command tests use a fresh random marker for every request, rather than accepting output from an earlier one. Persistence validation must restore from committed artifacts and verify contents, not merely read cached data back within the same running process.

## Validation priorities for three mechanism groups

### Separate generic prepared resources from identity-bound state

One set of generic KVM/vCPU resources serves multiple images or snapshots. Artifact authentication, persistence, and identity renewal are prepared early or overlapped according to their dependencies.

Vary catalog count and workload, measuring hit rate, claim latency, preparation cost, FD count, disk usage, and total memory. Verify correct rejection or fallback for expired authorization and mismatched device state.

### Reusable representations and repeated materialization

The same authenticated state is reused across storage, preparation, and execution stages, while changes are stored separately.

Account separately for original backing artifacts, expanded caches, shared file pages, private pages, indexes, and writable bitmaps. Compare with per-instance agents and per-instance decoding, and identify degradation boundaries under write-intensive and multi-image workloads.

### Shorten restore dependencies while preserving durability barriers

Restore waiting is decomposed into data dependencies, duplicate processing, control-plane handoff, and independent work that can overlap.

Record full request timelines, threads, and I/O attribution. Compare changes under the same budget, checking whether a latency reduction also involves earlier responses, extra caching, or weaker synchronization guarantees.

## Suggested ablation matrix

| Comparison | Mechanism tested | Observe together |
| --- | --- | --- |
| Ordinary restore vs pre-created KVM/vCPUs | Hardware-resource preparation | Ready/print, preparation time, idle-pool memory |
| Repeated parsing/opening vs single-use prepared materials | Artifact and disk handoff | Read/decode counts, file opens, authentication and I/O time |
| Separate Go agents vs shared controller | Fixed control overhead | PSS, cgroup usage, FDs, failure scope |
| Heap indexes/full bitmaps vs shared indexes/lazy bitmaps | Metadata memory | Total memory across slot/instance counts and after writes |
| Expanded copies vs private mapping of authenticated files | Restore representation conversion | CPU, bytes copied, page cache, fault count |
| Serial vs current bounded delta reads | Overlapping I/O waits | Same buffer budget, source decode memory, median/tail |
| Maximum redo reservation vs on-demand reservation | Fixed storage cost of empty disks | Physical growth per slot/across slots, first write, crash recovery |
| Small-zero-range bridging off/on | Chunk fragmentation and space tradeoff | Chunk count, read count, explicit bytes, RSS/PSS/page cache |

Change only the condition being tested. Retain failures and timeouts instead of reporting only the fastest successful samples. Some comparisons require implementation changes rather than existing configuration switches.

## Additional validation dimensions

Vary multi-image catalog size; cold/warm caches and actual backing-store fetches; total memory as pages become dirty; tails and refill scheduling under sustained bursts; references and reclamation across crashes; and cross-machine restoration. Product comparisons must align preparation policies, durability, and security guarantees.
