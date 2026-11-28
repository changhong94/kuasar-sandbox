# Source Map

[Chinese version](source-map_zh.md)

[Back to overview](README.md)

Implementation entry points and tests are organized below by mechanism. Source links are relative to this file and open the current workspace code. The table below and `source-lock.json` record the corresponding versions.

## Component versions

Full commits are recorded in [source-lock.json](source-lock.json). Cross-repository links depend on the existing multi-repository layout and work in the local workspace. A single-repository page on GitHub cannot automatically resolve these paths across repositories.

| Repository | Commit | Role |
| --- | --- | --- |
| `kuasar-sandbox` | `39fdcee409f2` | Platform integration and documentation |
| `sandboxer` | `3d5628d18aaf` | VM runtime and resources |
| `orchestrator` | `f33771c60989` | Control plane and resource pools |
| `accelerator` | `50af8bb941eb` | Artifacts, storage, and caching |
| `guest-runtime` | `296f7763e1ce` | Guest delivery |
| `connector` | `6b48c8f450da` | Network capabilities |
| `cloud-hypervisor` | `f1825a2d10af` | KVM and device restore |

<a id="s1"></a>
## S1: System boundaries and upstream foundations

Responsibility boundaries for control, runtime, and data access, together with artifact identity and sparse representation.

- [kuasar-sandbox/docs/architecture.md](../architecture.md): Cross-component responsibilities.
- [sandboxer/docs/runtime.md](../../../sandboxer/docs/runtime.md): Runtime and capture/restore boundaries.
- [accelerator/docs/artifacts.md](../../../accelerator/docs/artifacts.md): Artifacts, identity, and sparse representation.

<a id="s2"></a>
## S2: Image catalogs and generic restore pools

Distinguish image-template materials, restore slots, ordinary cold creation, and derivation from a running parent.

- [orchestrator/scripts/image-template/prepare.py](../../../orchestrator/scripts/image-template/prepare.py): Image-template preparation and initial cache population.
- [orchestrator/internal/orch/image_template.go](../../../orchestrator/internal/orch/image_template.go): Catalog selection and compatibility requirements.
- [sandboxer/pkg/sandbox/imageconf.go](../../../sandboxer/pkg/sandbox/imageconf.go): OCI configuration merging and placeholder semantics.
- [orchestrator/cmd/node-ctl/prepared_vm.go](../../../orchestrator/cmd/node-ctl/prepared_vm.go): Preparation, handoff, and lifecycle.

<a id="s3"></a>
## S3: KVM and vCPU reuse

Pre-created VM profiles; reusing a dedicated restore slot and retaining the parent VM are separate paths.

- [cloud-hypervisor/vmm/src/lib.rs](../../../../cloud-hypervisor/vmm/src/lib.rs): vmm_prepare and vm_restore.
- [cloud-hypervisor/vmm/src/vm.rs](../../../../cloud-hypervisor/vmm/src/vm.rs): new_with_inherited_memory and object reuse.
- [sandboxer/pkg/sandbox/prepared_restore.go](../../../sandboxer/pkg/sandbox/prepared_restore.go): Pre-created CH holders.

<a id="s4"></a>
## S4: Single-use restore plans and artifact handoff

Preserve source authentication, binding, single-use consumption, and cleanup rather than removing all request-path validation.

- [orchestrator/internal/taskartifact/slot_material.go](../../../orchestrator/internal/taskartifact/slot_material.go): PrepareSlot and Claim.
- [sandboxer/pkg/restore/slot_plan.go](../../../sandboxer/pkg/restore/slot_plan.go): Prepared restore plans.
- [sandboxer/pkg/restore/slot_receipt.go](../../../sandboxer/pkg/restore/slot_receipt.go): Preparation receipts and shape binding.
- [sandboxer/pkg/restore/prepared_disks.go](../../../sandboxer/pkg/restore/prepared_disks.go): Transfer of open disk backends.

<a id="s5"></a>
## S5: Parallel restore and connection confirmation

Satisfy persistence before submitting resume; overlap acknowledgment waiting and connection establishment, and cancel/join work on failure.

- [sandboxer/pkg/restore/persistence_barrier.go](../../../sandboxer/pkg/restore/persistence_barrier.go): beginPersistence and the join before resuming.
- [sandboxer/pkg/restore/resume_connect.go](../../../sandboxer/pkg/restore/resume_connect.go): resumeAndConnect.
- [sandboxer/pkg/restore/envd_init.go](../../../sandboxer/pkg/restore/envd_init.go): Restore initialization.
- [sandboxer/pkg/restore/resume_connect_test.go](../../../sandboxer/pkg/restore/resume_connect_test.go): Tests for ordering, cancellation, and error handling.

<a id="s6"></a>
## S6: Pool scheduling and listener readiness

Separate prepared inventory from running capacity, and explicitly signal when a listener actually accepts connections.

- [orchestrator/internal/orch/runpool.go](../../../orchestrator/internal/orch/runpool.go): Pool state and scheduling.
- [orchestrator/cmd/node-ctl/shared_listener.go](../../../orchestrator/cmd/node-ctl/shared_listener.go): Shared-listener lifecycle.
- [orchestrator/deploy/shared-vm-controller.service](../../../orchestrator/deploy/shared-vm-controller.service): Shared-service startup readiness contract.

<a id="s7"></a>
## S7: Shared host controller

Reduce per-instance Go runtimes while retaining independent identities, cgroups, and resource ownership.

- [orchestrator/cmd/node-ctl/shared_run.go](../../../orchestrator/cmd/node-ctl/shared_run.go): Shared run requests and capability ownership.
- [orchestrator/cmd/node-ctl/shared_controller.go](../../../orchestrator/cmd/node-ctl/shared_controller.go): Shared-holder handoff.
- [sandboxer/app/ctl/embedded.go](../../../sandboxer/app/ctl/embedded.go): Embedded instance execution entry point.
- [orchestrator/cmd/node-ctl/shared_recovery_test.go](../../../orchestrator/cmd/node-ctl/shared_recovery_test.go): Recovery and lifecycle tests.

<a id="s8"></a>
## S8: Shared immutable indexes and lazy bitmaps

Read-only sharing does not include instance-writable bitmaps.

- [accelerator/pkg/immutableindex/cache_linux.go](../../../accelerator/pkg/immutableindex/cache_linux.go): Budgets, authentication, read-only mappings, and eviction.
- [accelerator/pkg/immutableindex/README.md](../../../accelerator/pkg/immutableindex/README.md): Cache scope and memory accounting.
- [sandboxer/pkg/diffstore/single_presence.go](../../../sandboxer/pkg/diffstore/single_presence.go): Presence data structures.
- [sandboxer/pkg/diffstore/bitmap_lazy_test.go](../../../sandboxer/pkg/diffstore/bitmap_lazy_test.go): Lazy-bitmap tests.

<a id="s9"></a>
## S9: Template-memory caches and duplicate residency

Original snapshots remain authoritative; optional expanded caches have budgets and active leases.

- [sandboxer/pkg/restore/template_memory.go](../../../sandboxer/pkg/restore/template_memory.go): Read-only sparse RAM caches and leases.
- [sandboxer/pkg/restore/packed_source_cache.go](../../../sandboxer/pkg/restore/packed_source_cache.go): Page-cache reclamation hints for packed sources.
- [sandboxer/pkg/restore/template_residency.go](../../../sandboxer/pkg/restore/template_residency.go): Residency observation, bounded readahead, and reclamation on exit.
- [sandboxer/pkg/restore/template_compare.go](../../../sandboxer/pkg/restore/template_compare.go): Reuse of authenticated baselines and file capabilities.

<a id="s10"></a>
## S10: Disk parents and checkpoints

Retain immutable backing artifacts and pins, never active writable heads.

- [sandboxer/pkg/artifact/checkpoint_link.go](../../../sandboxer/pkg/artifact/checkpoint_link.go): Retention of immutable backing artifacts.
- [sandboxer/pkg/artifact/checkpoint_materialize.go](../../../sandboxer/pkg/artifact/checkpoint_materialize.go): Disk reconstruction and fallback.
- [sandboxer/pkg/diffstore/durable_flush.go](../../../sandboxer/pkg/diffstore/durable_flush.go): Durable flush.
- [sandboxer/pkg/artifact/checkpoint_pin_release_test.go](../../../sandboxer/pkg/artifact/checkpoint_pin_release_test.go): Pin lifecycle tests.

<a id="s11"></a>
## S11: Transactional write amplification and redo reservation

Coalesce work within transactions without reducing durability barriers.

- [sandboxer/pkg/diffstore/internal/versioned/transaction.go](../../../sandboxer/pkg/diffstore/internal/versioned/transaction.go): Transactional writes, redo, and reserveRedo.
- [sandboxer/pkg/diffstore/internal/versioned/bitmap.go](../../../sandboxer/pkg/diffstore/internal/versioned/bitmap.go): Batched bitmap updates.
- [sandboxer/pkg/diffstore/internal/versioned/tree.go](../../../sandboxer/pkg/diffstore/internal/versioned/tree.go): Transactional tree updates.
- [sandboxer/pkg/diffstore/internal/versioned/direct_linux.go](../../../sandboxer/pkg/diffstore/internal/versioned/direct_linux.go): Low-level write contract.

<a id="s12"></a>
## S12: Snapshot capture and the configured persistence target

Consistent state capture, memory-delta representation, and configuration-selected persistence destinations.

- [sandboxer/pkg/snapshot/take.go](../../../sandboxer/pkg/snapshot/take.go): Consistent state and S/E generation.
- [sandboxer/pkg/snapshot/memory_delta.go](../../../sandboxer/pkg/snapshot/memory_delta.go): CompareFrozenMemory.
- [sandboxer/pkg/snapshot/sink.go](../../../sandboxer/pkg/snapshot/sink.go): Artifact sinks.
- [sandboxer/pkg/snapshot/writeback.go](../../../sandboxer/pkg/snapshot/writeback.go): Writeback hints and final synchronization boundary.
- [orchestrator/internal/orch/snapshot_runtime.go](../../../orchestrator/internal/orch/snapshot_runtime.go): Snapshot runtime configuration.

<a id="s13"></a>
## S13: Small-zero-range bridging and chunk stability

Bridging changes only the encoding layout of known zeros; short reads must not alter CDC content boundaries.

- [sandboxer/pkg/snapshot/released_memory.go](../../../sandboxer/pkg/snapshot/released_memory.go): 64 KiB range limit and 4 MiB total budget.
- [sandboxer/pkg/snapshot/private_chunk_layout_test.go](../../../sandboxer/pkg/snapshot/private_chunk_layout_test.go): Logical-byte equivalence and budget tests.
- [accelerator/pkg/manifest/chunker](../../../accelerator/pkg/manifest/chunker): Chunking implementation directory.

<a id="s14"></a>
## S14: Local-file capabilities and private mappings

The final layered source can expose authenticated read-only file ranges; a missing upper layer cannot be replaced by its parent.

- [sandboxer/pkg/restore/private_local.go](../../../sandboxer/pkg/restore/private_local.go): planPrivateLocal and FD handoff.
- [sandboxer/pkg/restore/private_pager.go](../../../sandboxer/pkg/restore/private_pager.go): Restore representation selection and protocol.
- [cloud-hypervisor/vmm/src/memory_manager.rs](../../../../cloud-hypervisor/vmm/src/memory_manager.rs): Private mappings, delta installation, and fault registration.
- [sandboxer/pkg/restore/private_local_test.go](../../../sandboxer/pkg/restore/private_local_test.go): Layer/range validation tests.

<a id="s15"></a>
## S15: Native UFFD and chunk reads

Preserve urgent-page handling, chunk windows, lifecycle checks, and installation correctness.

- [sandboxer/pkg/restore/private_native_uffd.go](../../../sandboxer/pkg/restore/private_native_uffd.go): Integration of private memory with the native handler.
- [sandboxer/pkg/uffd/fault.go](../../../sandboxer/pkg/uffd/fault.go): Fault and installation paths.
- [sandboxer/pkg/uffd/source_stream.go](../../../sandboxer/pkg/uffd/source_stream.go): Source read windows.
- [accelerator/pkg/manifest/fetch/chunk_window.go](../../../accelerator/pkg/manifest/fetch/chunk_window.go): Chunk-window capability.

<a id="s16"></a>
## S16: Bounded parallel reads of small deltas

4 workers reuse one 64 KiB payload buffer, publish in wire order, and join before completion.

- [sandboxer/pkg/restore/private_delta.go](../../../sandboxer/pkg/restore/private_delta.go): writePrivateDelta.
- [sandboxer/pkg/restore/private_delta_test.go](../../../sandboxer/pkg/restore/private_delta_test.go): Tests for concurrency, ordering, errors, and boundaries.
- [accelerator/pkg/manifest/fetch/fault_trace.go](../../../accelerator/pkg/manifest/fetch/fault_trace.go): Authenticated-read timing records.

<a id="s17"></a>
## S17: Repeated source reads and observability

Determine whether results can be reused first, and distinguish read waiting, decoding, and page installation.

- [sandboxer/pkg/restore/source_hint.go](../../../sandboxer/pkg/restore/source_hint.go): Reuse only Bundle sources with the correct scope.
- [sandboxer/pkg/restore/source_hint_test.go](../../../sandboxer/pkg/restore/source_hint_test.go): Source-hint tests.
- [sandboxer/pkg/uffd/fault_timeline.go](../../../sandboxer/pkg/uffd/fault_timeline.go): Fault-stage timeline.
- [orchestrator/internal/store/store.go](../../../orchestrator/internal/store/store.go): Control-state persistence and authenticated-lookup timing.

<a id="s18"></a>
## S18: Direct derivation from a running parent

Inherit private RAM and retain parent KVM objects; template restoration is not a substitute.

- [sandboxer/pkg/runtime/native_fork.go](../../../sandboxer/pkg/runtime/native_fork.go): ForkNative.
- [cloud-hypervisor/vmm/src/fork.rs](../../../../cloud-hypervisor/vmm/src/fork.rs): Safe host fork and parent/child reconstruction.
- [sandboxer/pkg/sandbox/private_ram.go](../../../sandboxer/pkg/sandbox/private_ram.go): Private RAM mode.
- [sandboxer/pkg/runtime/private_ram_kvm_test.go](../../../sandboxer/pkg/runtime/private_ram_kvm_test.go): KVM/private-RAM validation.

<a id="s19"></a>
## S19: Network isolation and child-process ownership

Independent capabilities, Guest identity ACKs, pidfds, and bounded cleanup.

- [sandboxer/pkg/restore/fork_network.go](../../../sandboxer/pkg/restore/fork_network.go): Restore identity and network isolation.
- [sandboxer/pkg/tapfd/fork_gate.go](../../../sandboxer/pkg/tapfd/fork_gate.go): TAP gating.
- [sandboxer/pkg/sandbox/inherited_process.go](../../../sandboxer/pkg/sandbox/inherited_process.go): Child-process ownership.
- [sandboxer/pkg/sandbox/inherited_handoff.go](../../../sandboxer/pkg/sandbox/inherited_handoff.go): Inherited-VM handoff.

<a id="s20"></a>
## S20: Ready and state publication

Restore results, persistence, and initialization jointly constrain publication of usable state.

- [orchestrator/internal/orch/readiness.go](../../../orchestrator/internal/orch/readiness.go): System readiness publication.
- [sandboxer/pkg/restore/readiness_test.go](../../../sandboxer/pkg/restore/readiness_test.go): Restore-readiness validation.
- [sandboxer/app/ctl/readiness.go](../../../sandboxer/app/ctl/readiness.go): CLI/runtime-control completion boundaries.
- [kuasar-sandbox/docs/performance.md](../performance.md): Platform measurement methodology.
