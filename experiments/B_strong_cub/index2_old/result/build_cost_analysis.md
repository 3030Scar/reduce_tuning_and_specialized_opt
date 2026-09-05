# B/index2 build-cost analysis — evidence and decision questions

## Purpose and boundary

This note explains why the completed `B_strong_cub/index2` execution took substantial time, especially in policy compilation. It is evidence for a later web-GPT decision; it does **not** authorize a new search space, a new build strategy, or `B/index3`.

All figures come from the append-only `completion.sqlite` of `results/experiments/exp_3ddcd44ce15a0dc7/`. They are cumulative recorded process wall times across the original run and resumes, not the elapsed time of one uninterrupted session. Build and measurement totals must not be interpreted as raw performance results.

## Observed cost

| Activity | Successful attempts | Recorded wall time | Mean per attempt |
|---|---:|---:|---:|
| pass1 policy build | 993 | 17,801.100 s (4 h 56 m 41 s) | 17.927 s |
| pass2 policy build | 86 | 1,487.185 s (24 m 47 s) | 17.293 s |
| **all policy build** | **1,079** | **19,288.285 s (5 h 21 m 28 s)** | **17.876 s** |
| pass1 measurement attempt | 1,076 | 5,509.860 s | 5.121 s |
| pass2 measurement attempt | 86 | 436.735 s | 5.078 s |
| **all measurement** | **1,162** | **5,946.595 s (1 h 39 m 7 s)** | **5.118 s** |

On the directly comparable build-plus-measurement subtotal of 25,234.880 s, builds account for **76.4%**. Thermal preconditioning, Default anchors, telemetry, filesystem copies, resume work, and analysis are outside this two-column subtotal, so this percentage is a build-pressure indicator rather than a full end-to-end wall-clock budget.

## Why one policy requires one build

The current runner deliberately performs the following for each nominal label:

1. It writes that policy's compile-time `generated/b1_policy_config.h`.
2. It invokes `cmake --build <project-build> --target reduce_project_policy_bench --parallel 4`.
3. It snapshots the resulting executable under the label-specific cache name and preserves the build log/attempt in SQLite.
4. Only after all pending labels of a 64-label shard are prepared does it perform the GPU measurement segments.

The policy is a compile-time CUB template selection, not merely a runtime scalar argument. The per-label compilation therefore protects exact-policy semantics, binary provenance, candidate-level retry evidence, and later resume. Building the complete shard before measuring also keeps compiler CPU/disk activity out of the performance segment and makes each cached executable addressable by its nominal label.

`--parallel 4` does not mean four policies are compiled at once. The runner calls the build function serially for each label; the flag only lets the build tool parallelize work *inside one target*. In this target the policy-dependent CUDA translation unit is the dominant work, so there is little independent intra-target work to overlap.

## Why simple deduplication is not currently valid

The 1044 nominal labels map to 804 resolved policies, including 24 alias classes (maximum multiplicity 17). That superficially suggests avoiding some compiles. However, this round's three alias-equivalence checks were all `NOT_SUPPORTED`: labels with the same recorded resolved tuple did not remain within the discovery allowance. Per `decision.md`, pass2 therefore retained nominal labels independently. Treating aliases as compile-equivalent in a future official search would change the experiment's semantics unless a new decision first authorizes and validates that equivalence.

Cross-experiment reuse is already partly implemented and remains safe only with full provenance. This round recorded 225 reused binary/provenance records; reuse avoids rebuilding an already verified identical artifact, but it cannot justify reuse when label, resolved policy, source/CCCL revision, build flags, architecture, binary hash, or benchmark semantics differ.

## Candidate acceleration directions for a future decision

| Direction | Potential benefit | Required proof / main risk |
|---|---|---|
| Parallel independent policy builds in isolated build/output directories | Directly reduces CPU-side pre-build elapsed time on a machine with spare CPU, RAM, and disk bandwidth. | Must retain per-label logs, snapshots and hashes; cap concurrency experimentally; finish builds before Thermal V2 and re-precondition before GPU measurement. Disk/RAM contention and laptop thermals can reduce or reverse the gain. |
| Narrow the CMake dependency graph / compile only the generated policy TU | Reduces the roughly 17.9 s cost per label without changing candidate count. | Verify every compile command and binary semantic/hash provenance; do not accidentally reuse an object built with a different generated header. |
| Use a supported compiler cache (for example a Windows-compatible CUDA cache) | May reuse unchanged preprocessing/toolchain work across resumes. | Must first demonstrate cache hit behavior with a changing generated header, and record compiler/cache versions plus output binary hashes. It may offer little benefit if the header invalidates the relevant cache key. |
| Content-addressed binary cache across approved experiments | Avoids rebuilding a policy known to be identical. | Keep the current strict provenance check; never reuse from an unverified dirty source or changed protocol/benchmark target. |
| One generated multi-policy executable with runtime dispatch | Could amortize configure/link overhead and compile multiple instantiations together. | Non-trivial engineering change: binary size, compile cost, dispatch behavior, and benchmark equivalence must be validated against the current exact-policy executable before it can replace it. |
| Alias/resolved-policy compile deduplication | Could reduce work where many nominal labels resolve alike. | **Not permitted from this evidence alone.** The current alias-equivalence result is `NOT_SUPPORTED`; this requires a new research decision and an equivalence protocol. |

## Questions for the web GPT before another long search

1. Should the next decision authorize an engineering-only build-acceleration pilot on a frozen subset, with no performance ranking or search-space change?
2. If yes, which route should be tested first: bounded isolated-directory parallelism, dependency-graph reduction, compiler cache, or multi-policy dispatch?
3. What acceptance evidence is required before adoption: exact candidate manifest retention, per-label binary SHA-256/provenance, clean CCCL state, successful correctness, and a small before/after build-cost table are recommended minimums.
4. What concurrency cap is acceptable for this laptop, and must a fresh Thermal V2 run follow every parallel compile phase before any GPU timing?
5. Should alias deduplication remain explicitly out of scope until a future decision defines an empirical equivalence test strong enough to support it?

No acceleration direction above is selected or implemented by this document.
