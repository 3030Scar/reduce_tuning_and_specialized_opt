# P0 issues and pending decisions

## P0 blockers

None. The P0 engineering gate passed.

## Must be decided before formal later-stage evaluation

1. Correctness `rtol=1e-4` and `atol=1e-3` are provisional and explicitly marked `P1_PENDING`; P1 decision must approve or replace them.
2. Final-cold preconditioning/wait fields remain `P1_PENDING`; no duration was invented in P0.
3. The official smoke showed repeated GPU clock throttling, high noise and a timeout against NVBench's noise/min-time criteria. P1 must define clock/power/preconditioning handling before interpreting performance.

## Build/toolchain issues

1. NVBench pins its own commit, but a transitive RAPIDS CMake branch is movable. A fresh fetch required CMake 4.0, while this machine has 3.31.2. P0 reused the source snapshot already populated by the successful official CCCL configure. For reproducible P1, choose either a CMake 4 toolchain or an explicit, reviewed transitive-source lock/official CCCL superbuild path.
2. VS Developer environment is required because the ordinary PATH also contains an obsolete MSVC 12.00 x86 compiler.
3. CUDA 12.6 does not officially support installed MSVC 19.44; builds required `-allow-unsupported-compiler`.
4. Official upstream `/WX` required environment-only suppression of C4244/C4267/C4457. Project-side NVBench also emits a very large number of non-fatal MSVC warnings.
5. CUPTI `lib64` is not globally available to the executable loader; it must be added to the run process PATH.

## Evidence note

The first Harness attempt is preserved and succeeded at runtime, but its then-current parser looked for the wrong sample-size tag and stored zero sample counts. The parser was corrected to `nv/cold/sample_size`; a new append-only attempt passed with nonzero counts and raw hashes. No raw evidence was overwritten.

## Repository state

During the user interruption/final verification window, an external action created commit `ad58f625abd519fe0b6a4470c8eccf9701072afb` (`Initial P0 reduce optimization harness`) and updated `origin/main`. This agent did not run `git commit` or `git push` and did not rewrite that history.

That same external update added `experiments/` to `.gitignore`. Consequently, `experiments/A_pilot/index1/result/` exists locally and is complete, but Git currently ignores it. If the staged decision/result record is intended to be versioned, the next explicit repository action should review that ignore rule and add the result package; P0 did not override the external change.
