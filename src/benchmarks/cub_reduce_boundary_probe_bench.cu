#include "common/reduce_variant_runner.cuh"

#include <cstddef>
#include <stdexcept>
#include <string>

namespace {

// P2-4 boundary expansion probe (decision_P2.md §7).
//
// The frozen 50-variant Stage A grid (cub_reduce_tuning_bench.cu) is deliberately
// left untouched so its declared search space stays exactly TPB{128,256,512,768,1024}
// x IPT{7,12,16,20,24} x VEC{2,4}. This is a separate, clearly-labelled experimental
// probe that expands the search space around the best in-grid cell v30 = (768,7,2)
// along each axis by one step OFF the frozen edge, to answer "is the optimum on
// the frozen boundary or inside the grid?".
//
// Registered neighborhood: TPB={768}, IPT={6,7,8}, VEC={1,2,4}.
//   - In-grid anchors (re-measured in-session for fair within-probe comparison):
//       (768,7,2) = v30  [best of the 50-cell sweep]
//       (768,7,4) = v31  [VEC-axis in-grid neighbor]
//   - Out-of-grid boundary probes (the actual §7 expansion):
//       (768,6,2)  IPT below the frozen min (7)
//       (768,8,2)  IPT interior to the frozen band (between 7 and 12)
//       (768,7,1)  VEC below the frozen min (2)
//
// Same CUDA body, same correctness gate, same summary tags as the frozen bench
// (shared via common/reduce_variant_runner.cuh) so probe timings are directly
// comparable to the 200-cell sweep results.
void cub_reduce_fp32_sum_boundary_probe(nvbench::state& state) {
  const auto n = static_cast<std::size_t>(state.get_int64("N"));
  const auto tpb = state.get_int64("TPB");
  const auto ipt = state.get_int64("IPT");
  const auto vec = state.get_int64("VEC");

#define BPROBE_CASE(T, I, V) \
  if (tpb == (T) && ipt == (I) && vec == (V)) { \
    reduce_harness::run_variant<T, I, V>(state, n); \
    return; \
  }
  BPROBE_CASE(768, 6, 1)
  BPROBE_CASE(768, 6, 2)
  BPROBE_CASE(768, 6, 4)
  BPROBE_CASE(768, 7, 1)
  BPROBE_CASE(768, 7, 2)
  BPROBE_CASE(768, 7, 4)
  BPROBE_CASE(768, 8, 1)
  BPROBE_CASE(768, 8, 2)
  BPROBE_CASE(768, 8, 4)
#undef BPROBE_CASE

  throw std::runtime_error(
    "boundary probe variant outside declared probe set: TPB=" + std::to_string(tpb) + " IPT="
    + std::to_string(ipt) + " VEC=" + std::to_string(vec));
}

}  // namespace

NVBENCH_BENCH(cub_reduce_fp32_sum_boundary_probe)
    .set_name("cub_reduce_boundary_probe_fp32_sum")
    .add_int64_axis("N", {4096, 65536, 262144, 268435456})
    .add_int64_axis("TPB", {768})
    .add_int64_axis("IPT", {6, 7, 8})
    .add_int64_axis("VEC", {1, 2, 4});
