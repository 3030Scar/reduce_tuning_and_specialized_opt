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

template <int TPB, int IPT, int VEC>
void run_variant(nvbench::state& state, std::size_t n) {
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
  if (const auto err = cudaMemcpy(
          d_in, input.data(), n * sizeof(float_t), cudaMemcpyHostToDevice);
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
        cuda::execution::tune(reduce_harness::CubTunedPolicySelector<TPB, IPT, VEC>{}));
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
    throw std::runtime_error(
      std::string("cudaStreamSynchronize failed: ") + cudaGetErrorString(err));
  }
  if (const auto err = cudaMemcpy(&observed, d_out, sizeof(float_t), cudaMemcpyDeviceToHost);
      err != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(
      std::string("cudaMemcpy d_out readback failed: ") + cudaGetErrorString(err));
  }

  cudaFree(d_in);
  cudaFree(d_out);

  const auto correctness = reduce_harness::evaluate_correctness(n, observed, reference);
  if (!correctness.pass) {
    throw std::runtime_error(
      "CUB tuning correctness failed for TPB=" + std::to_string(TPB) + " IPT=" + std::to_string(IPT)
      + " VEC=" + std::to_string(VEC) + " N=" + std::to_string(n)
      + " observed=" + std::to_string(observed) + " reference=" + std::to_string(reference));
  }
}

void cub_reduce_fp32_sum_tuning(nvbench::state& state) {
  const auto n = static_cast<std::size_t>(state.get_int64("N"));
  const auto tpb = state.get_int64("TPB");
  const auto ipt = state.get_int64("IPT");
  const auto vec = state.get_int64("VEC");

  // Frozen 50-variant Stage A subset (decision_P2.md §3.1):
  // TPB {128,256,512,768,1024} x IPT {7,12,16,20,24} x Vec {2,4}.
  // The registered axes enumerate exactly this grid, so every combination is a
  // declared variant; the macro is a runtime (tpb,ipt,vec) -> NTTP specialization dispatch.
#define REDUCE_CASE(T, I, V) \
  if (tpb == (T) && ipt == (I) && vec == (V)) { \
    run_variant<T, I, V>(state, n); \
    return; \
  }
#define REDUCE_CASES_VECT(T, I) REDUCE_CASE(T, I, 2) REDUCE_CASE(T, I, 4)
#define REDUCE_CASES_IPT(T) \
  REDUCE_CASES_VECT(T, 7) \
  REDUCE_CASES_VECT(T, 12) \
  REDUCE_CASES_VECT(T, 16) \
  REDUCE_CASES_VECT(T, 20) \
  REDUCE_CASES_VECT(T, 24)
  REDUCE_CASES_IPT(128)
  REDUCE_CASES_IPT(256)
  REDUCE_CASES_IPT(512)
  REDUCE_CASES_IPT(768)
  REDUCE_CASES_IPT(1024)
#undef REDUCE_CASES_IPT
#undef REDUCE_CASES_VECT
#undef REDUCE_CASE

  throw std::runtime_error(
    "variant outside declared search space: TPB=" + std::to_string(tpb) + " IPT="
    + std::to_string(ipt) + " VEC=" + std::to_string(vec));
}

}  // namespace

NVBENCH_BENCH(cub_reduce_fp32_sum_tuning)
    .set_name("cub_reduce_project_fp32_sum_tuning")
    .add_int64_axis("N", {4096, 65536, 262144, 268435456})
    .add_int64_axis("TPB", {128, 256, 512, 768, 1024})
    .add_int64_axis("IPT", {7, 12, 16, 20, 24})
    .add_int64_axis("VEC", {2, 4});
