// P2C-7 probe (decision_P2C.md §9): CUB `not_guaranteed` determinism env
// (single-kernel NONDETERMINISTIC / atomic path). SOTA retrieval found CUB
// officially flips multi_tile.reduce_algorithm to
// BLOCK_REDUCE_WARP_REDUCTIONS_NONDETERMINISTIC for `not_guaranteed`
// (tuning_reduce.cuh:451-454) and markets it as the faster path for smaller
// arrays. P2/P2C only measured the deterministic two-phase default
// (`run_to_run`), so the Strong CUB Baseline may be revised again.
//
// Tests two policies x `not_guaranteed` env at 4 N:
//   SEL 0: pass-aware joint winner (multi=512,16,4, single=256,16,2)
//   SEL 1: tied v30 (768,7,2 both passes)
// Correctness gate (P2-5 dual gate) runs per cell — atomic order changes the
// accumulation order, but must still satisfy atol 1e-3 + rtol 1e-4.
//
// Invocation (1 cell / 1 fresh process):
//   reduce_ndeterm_bench -b cub_reduce_project_fp32_sum_ndeterm --no-batch
//     --axis "N=4096" --axis "SEL=0" --jsonbin <evidence/p2c/ndeterm/cell.jsonbin>

#include "common/benchmark_common.cuh"
#include "implementations/cub/cub_policy_selector.cuh"

#include <cuda_runtime.h>
#include <cuda/std/functional>

#include <nvbench/nvbench.cuh>

#include <nvbench_helper.cuh>

#include <cstddef>
#include <stdexcept>
#include <string>

namespace {

using float_t = float;

template <int MTPB, int MIPT, int MVEC, int STPB, int SIPT, int SVEC>
void run_ndeterm(nvbench::state& state, std::size_t n) {
  const auto input = reduce_harness::make_input(n);
  const double reference = reduce_harness::host_reference(input);

  float_t* d_in = nullptr;
  float_t* d_out = nullptr;
  if (const auto err = cudaMalloc(reinterpret_cast<void**>(&d_in), n * sizeof(float_t));
      err != cudaSuccess) {
    throw std::runtime_error(std::string("cudaMalloc d_in failed: ") + cudaGetErrorString(err));
  }
  if (const auto err = cudaMalloc(reinterpret_cast<void**>(&d_out), sizeof(float_t));
      err != cudaSuccess) {
    cudaFree(d_in);
    throw std::runtime_error(std::string("cudaMalloc d_out failed: ") + cudaGetErrorString(err));
  }
  if (const auto err = cudaMemcpy(d_in, input.data(), n * sizeof(float_t), cudaMemcpyHostToDevice);
      err != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(std::string("cudaMemcpy d_in failed: ") + cudaGetErrorString(err));
  }

  state.add_element_count(n);
  state.add_global_memory_reads<float_t>(n);
  state.add_global_memory_writes<float_t>(1);

  caching_allocator_t alloc;
  state.exec(
    nvbench::exec_tag::gpu | nvbench::exec_tag::no_batch,
    [&](nvbench::launch& launch) {
      const auto env = cub_bench_env(
        alloc,
        launch,
        cuda::execution::require(cuda::execution::determinism::not_guaranteed),
        cuda::execution::tune(
          reduce_harness::CubPassAwarePolicySelector<MTPB, MIPT, MVEC, STPB, SIPT, SVEC>{}));
      const auto err = cub::DeviceReduce::Reduce(
        d_in,
        d_out,
        static_cast<std::int32_t>(n),
        cuda::std::plus<>{},
        float_t{0.0F},
        env);
      if (err != cudaSuccess) {
        throw std::runtime_error(std::string("cub::DeviceReduce::Reduce failed: ")
          + cudaGetErrorString(err));
      }
    });

  float_t observed = 0.0F;
  if (const auto err = cudaStreamSynchronize(nullptr); err != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(std::string("cudaStreamSynchronize failed: ") + cudaGetErrorString(err));
  }
  if (const auto err = cudaMemcpy(&observed, d_out, sizeof(float_t), cudaMemcpyDeviceToHost);
      err != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(std::string("cudaMemcpy d_out readback failed: ") + cudaGetErrorString(err));
  }
  cudaFree(d_in);
  cudaFree(d_out);

  const auto correctness = reduce_harness::evaluate_correctness(n, observed, reference);
  if (!correctness.pass) {
    throw std::runtime_error(
      "CUB not_guaranteed correctness failed for multi=(TPB=" + std::to_string(MTPB)
      + " IPT=" + std::to_string(MIPT) + " VEC=" + std::to_string(MVEC) + ") single=(TPB="
      + std::to_string(STPB) + " IPT=" + std::to_string(SIPT) + " VEC=" + std::to_string(SVEC)
      + ") N=" + std::to_string(n) + " observed=" + std::to_string(observed)
      + " reference=" + std::to_string(reference));
  }
}

void cub_reduce_fp32_sum_ndeterm(nvbench::state& state) {
  const auto n = static_cast<std::size_t>(state.get_int64("N"));
  const auto sel = state.get_int64("SEL");

  // SEL 0: pass-aware joint winner (512,16,4 / 256,16,2). SEL 1: tied v30 (768,7,2).
  // SEL 2..5: not_guaranteed with SMALL multi_tile (atomic kernel grid > 1 at
  // N=4096) to test whether a multi-block atomic single-pass breaks the
  // ~6 us single-block floor (decision_P2C.md §9 P2C-8).
  if (sel == 0) { run_ndeterm<512, 16, 4, 256, 16, 2>(state, n); return; }
  if (sel == 1) { run_ndeterm<768, 7, 2, 768, 7, 2>(state, n); return; }
  if (sel == 2) { run_ndeterm<128, 8, 4, 256, 16, 2>(state, n); return; }
  if (sel == 3) { run_ndeterm<128, 16, 4, 256, 16, 2>(state, n); return; }
  if (sel == 4) { run_ndeterm<256, 8, 4, 256, 16, 2>(state, n); return; }
  if (sel == 5) { run_ndeterm<64, 16, 4, 256, 16, 2>(state, n); return; }

  throw std::runtime_error("P2C-7: SEL outside declared set: " + std::to_string(sel));
}

}  // namespace

NVBENCH_BENCH(cub_reduce_fp32_sum_ndeterm)
    .set_name("cub_reduce_project_fp32_sum_ndeterm")
    .add_int64_axis("N", {4096, 65536, 262144, 268435456})
    .add_int64_axis("SEL", {0, 1, 2, 3, 4, 5});
