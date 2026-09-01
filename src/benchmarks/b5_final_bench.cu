#include "b5_final_config.h"

#include "common/benchmark_common.cuh"
#include "common/cuda_check.cuh"
#include "implementations/cub/cub_policy_selector.cuh"

#include <cub/device/device_reduce.cuh>
#include <cuda/__execution/tune.h>
#include <cuda/std/functional>
#include <nvbench_helper.cuh>
#include <thrust/device_vector.h>
#include <thrust/iterator/counting_iterator.h>
#include <thrust/transform.h>

#include <cstdint>
#include <stdexcept>

namespace {
constexpr cub::BlockReduceAlgorithm algorithm_from_macro(int value) {
  return value == 0 ? cub::BLOCK_REDUCE_WARP_REDUCTIONS : cub::BLOCK_REDUCE_RAKING_COMMUTATIVE_ONLY;
}
constexpr cub::CacheLoadModifier load_from_macro(int value) {
  return value == 0 ? cub::LOAD_DEFAULT : cub::LOAD_LDG;
}
template <int MTPB, int MIPT, int MVEC, int MALG, int MLOAD, int STPB, int SIPT, int SVEC, int SALG, int SLOAD>
using Policy = reduce_harness::PassAwareReducePolicySelector<MTPB, MIPT, MVEC, algorithm_from_macro(MALG), load_from_macro(MLOAD), STPB, SIPT, SVEC, algorithm_from_macro(SALG), load_from_macro(SLOAD)>;
#define B5_POLICY_TYPE(prefix) Policy<prefix##_MULTI_TPB, prefix##_MULTI_IPT, prefix##_MULTI_VEC, prefix##_MULTI_ALGORITHM, prefix##_MULTI_LOAD, prefix##_SINGLE_TPB, prefix##_SINGLE_IPT, prefix##_SINGLE_VEC, prefix##_SINGLE_ALGORITHM, prefix##_SINGLE_LOAD>
using N1024Policy = B5_POLICY_TYPE(B5_N1024);
using BestSinglePolicy = B5_POLICY_TYPE(B5_BEST_SINGLE);

struct InputValue { __host__ __device__ float operator()(std::size_t i) const { return static_cast<float>(static_cast<int>(i % 17) - 8) * 0.125F; } };
double analytical_reference(std::size_t n) { double r = 0.; for (std::size_t i = 0; i < n % 17; ++i) r += static_cast<double>(InputValue{}(i)); return r; }
template <typename Selector> void tuned_reduce(caching_allocator_t& a, nvbench::launch& l, float* in, float* out, int n) { auto e = cub_bench_env(a, l, cuda::execution::tune(Selector{})); _CCCL_TRY_CUDA_API(cub::DeviceReduce::Reduce, "B5 tuned Reduce failed", in, out, n, cuda::std::plus<>{}, 0.0F, e); }
void default_reduce(caching_allocator_t& a, nvbench::launch& l, float* in, float* out, int n) { auto e = cub_bench_env(a, l); _CCCL_TRY_CUDA_API(cub::DeviceReduce::Reduce, "B5 default Reduce failed", in, out, n, cuda::std::plus<>{}, 0.0F, e); }

void b5_final_fp32_sum(nvbench::state& state) {
  const auto n = static_cast<std::size_t>(state.get_int64("N"));
  thrust::device_vector<float> input(n); thrust::device_vector<float> output(1);
  thrust::transform(thrust::make_counting_iterator<std::size_t>(0), thrust::make_counting_iterator<std::size_t>(n), input.begin(), InputValue{});
  state.add_element_count(static_cast<std::int64_t>(n)); state.add_global_memory_reads<float>(static_cast<std::int64_t>(n)); state.add_global_memory_writes<float>(1); caching_allocator_t allocator;
  state.exec(nvbench::exec_tag::gpu | nvbench::exec_tag::no_batch, [&](nvbench::launch& launch) {
    auto* in = thrust::raw_pointer_cast(input.data()); auto* out = thrust::raw_pointer_cast(output.data());
    if constexpr (B5_IMPLEMENTATION == 0) default_reduce(allocator, launch, in, out, static_cast<int>(n));
    else if constexpr (B5_IMPLEMENTATION == 1) tuned_reduce<N1024Policy>(allocator, launch, in, out, static_cast<int>(n));
    else if constexpr (B5_IMPLEMENTATION == 2) { if (n == 1024) tuned_reduce<N1024Policy>(allocator, launch, in, out, static_cast<int>(n)); else default_reduce(allocator, launch, in, out, static_cast<int>(n)); }
    else tuned_reduce<BestSinglePolicy>(allocator, launch, in, out, static_cast<int>(n));
  });
  float observed{}; REDUCE_CUDA_CHECK(cudaMemcpy(&observed, thrust::raw_pointer_cast(output.data()), sizeof(float), cudaMemcpyDeviceToHost));
  if (!reduce_harness::evaluate_correctness(n, observed, analytical_reference(n), 1.0e-4, 1.0e-5).pass) throw std::runtime_error("B5 FP32 SUM correctness failed after timed region");
}
}  // namespace
NVBENCH_BENCH(b5_final_fp32_sum).set_name("b5_final_fp32_sum").add_int64_axis("N", {256, 1024, 4096, 16384, 65536, 262144, 1048576, 4194304, 16777216, 67108864, 268435456});
