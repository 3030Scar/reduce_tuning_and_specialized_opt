// P2C Stage C pass-aware bench (decision_P2C.md §3).
//
// Frees the CUB multi_tile / single_tile passes (ReducePolicy) so they are
// configured independently — the dimension P2 Stage A froze (multi == single,
// cub_policy_selector.cuh CubTunedPolicySelector). CUB's dispatch gate is on
// single_tile.tpb * single_tile.ipt (dispatch_reduce.cuh:983-988): N below the
// threshold runs a single-tile block (multi_tile ignored); N above it runs the
// multi_tile bulk pass + a single_tile fold.
//
// Coordinate / staged protocol (framework §8.3): this build instantiates ONLY
// the current step's declared coordinate pairs; anything else throws. The
// registered axes span the full frozen search space (§2.2 x §2.3) so later
// steps need no registration change — only the dispatch macro set below.
//
// Step 3 (this build): the joint winner pair (multi=v25 (512,16,4),
// single=s16 (256,16,2)) x full Core Set N in {4096, 65536, 262144,
// 268435456} = 4 declared cells. Regression: pass-aware must not hurt the
// DRAM-bound large-N regime.
//
// Invocation (1 cell / 1 fresh process, CUPTI-safe — decision_P2.md §12.4):
//   reduce_passaware_bench -b cub_reduce_project_fp32_sum_passaware --no-batch
//     --axis "N=4096" --axis "TPBM=512" --axis "IPTM=16" --axis "VECM=4"
//     --axis "TPBS=256" --axis "IPTS=16" --axis "VECS=2"
//     --jsonbin <evidence/p2c/step3/cell.jsonbin>

#include "common/benchmark_common.cuh"
#include "common/reduce_variant_runner.cuh"
#include "implementations/cub/cub_policy_selector.cuh"

#include <cuda_runtime.h>

#include <nvbench/nvbench.cuh>

#include <nvbench_helper.cuh>

#include <cstddef>
#include <stdexcept>
#include <string>

namespace {

void cub_reduce_fp32_sum_passaware(nvbench::state& state) {
  const auto n = static_cast<std::size_t>(state.get_int64("N"));
  const auto mt = state.get_int64("TPBM");
  const auto mi = state.get_int64("IPTM");
  const auto mv = state.get_int64("VECM");
  const auto st = state.get_int64("TPBS");
  const auto si = state.get_int64("IPTS");
  const auto sv = state.get_int64("VECS");

  // Step-3 declared coordinate set (decision_P2C.md §3.1): the joint winner
  // (multi=v25 (512,16,4), single=s16 (256,16,2)) plus the tied-v30 baseline
  // (768,7,2 both passes) for a same-session per-N gate comparison.
#define PASS_CASE(M, MI, MV, S, SI, SV) \
  if (mt == (M) && mi == (MI) && mv == (MV) && st == (S) && si == (SI) && sv == (SV)) { \
    reduce_harness::run_passaware_variant<M, MI, MV, S, SI, SV>(state, n); \
    return; \
  }
  PASS_CASE(512, 16, 4, 256, 16, 2)
  PASS_CASE(768, 7, 2, 768, 7, 2)
#undef PASS_CASE

  throw std::runtime_error(
    "P2C Step-3: pair outside declared coordinate set: multi=(TPBM=" + std::to_string(mt)
    + " IPTM=" + std::to_string(mi) + " VECM=" + std::to_string(mv) + ") single=(TPBS="
    + std::to_string(st) + " IPTS=" + std::to_string(si) + " VECS=" + std::to_string(sv) + ")");
}

}  // namespace

NVBENCH_BENCH(cub_reduce_fp32_sum_passaware)
    .set_name("cub_reduce_project_fp32_sum_passaware")
    .add_int64_axis("N", {4096, 65536, 262144, 268435456})
    .add_int64_axis("TPBM", {128, 256, 512, 768, 1024})
    .add_int64_axis("IPTM", {7, 12, 16, 20, 24})
    .add_int64_axis("VECM", {2, 4})
    .add_int64_axis("TPBS", {64, 128, 256, 512, 768, 1024})
    .add_int64_axis("IPTS", {7, 12, 16})
    .add_int64_axis("VECS", {2, 4});
