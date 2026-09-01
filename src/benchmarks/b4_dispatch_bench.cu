#include "b4_dispatch_config.h"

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
  return value == 0 ? cub::BLOCK_REDUCE_WARP_REDUCTIONS
                    : cub::BLOCK_REDUCE_RAKING_COMMUTATIVE_ONLY;
}

constexpr cub::CacheLoadModifier load_from_macro(int value) {
  return value == 0 ? cub::LOAD_DEFAULT : cub::LOAD_LDG;
}

template <int MTPB, int MIPT, int MVEC, int MALG, int MLOAD,
          int STPB, int SIPT, int SVEC, int SALG, int SLOAD>
using Policy = reduce_harness::PassAwareReducePolicySelector<
    MTPB, MIPT, MVEC, algorithm_from_macro(MALG), load_from_macro(MLOAD),
    STPB, SIPT, SVEC, algorithm_from_macro(SALG), load_from_macro(SLOAD)>;

#define B4_POLICY_TYPE(prefix) Policy<                                \
    prefix##_MULTI_TPB, prefix##_MULTI_IPT, prefix##_MULTI_VEC,       \
    prefix##_MULTI_ALGORITHM, prefix##_MULTI_LOAD,                    \
    prefix##_SINGLE_TPB, prefix##_SINGLE_IPT, prefix##_SINGLE_VEC,    \
    prefix##_SINGLE_ALGORITHM, prefix##_SINGLE_LOAD>

using FastTrack = B4_POLICY_TYPE(B4_FAST);
using N256 = B4_POLICY_TYPE(B4_N_256);
using N1024 = B4_POLICY_TYPE(B4_N_1024);
using N4096 = B4_POLICY_TYPE(B4_N_4096);
using N16384 = B4_POLICY_TYPE(B4_N_16384);
using N65536 = B4_POLICY_TYPE(B4_N_65536);
using N262144 = B4_POLICY_TYPE(B4_N_262144);
using N1048576 = B4_POLICY_TYPE(B4_N_1048576);
using N4194304 = B4_POLICY_TYPE(B4_N_4194304);
using N16777216 = B4_POLICY_TYPE(B4_N_16777216);
using N67108864 = B4_POLICY_TYPE(B4_N_67108864);
using N268435456 = B4_POLICY_TYPE(B4_N_268435456);

struct InputValue {
  __host__ __device__ float operator()(std::size_t index) const {
    return static_cast<float>(static_cast<int>(index % 17) - 8) * 0.125F;
  }
};

double analytical_reference(std::size_t n) {
  double result = 0.0;
  for (std::size_t index = 0; index < n % 17; ++index) {
    result += static_cast<double>(InputValue{}(index));
  }
  return result;
}

template <typename Selector>
void tuned_reduce(caching_allocator_t& allocator, nvbench::launch& launch,
                  float* input, float* output, int n) {
  auto env = cub_bench_env(allocator, launch, cuda::execution::tune(Selector{}));
  _CCCL_TRY_CUDA_API(cub::DeviceReduce::Reduce, "B4 tuned Reduce failed",
                     input, output, n, cuda::std::plus<>{}, 0.0F, env);
}

void default_reduce(caching_allocator_t& allocator, nvbench::launch& launch,
                    float* input, float* output, int n) {
  auto env = cub_bench_env(allocator, launch);
  _CCCL_TRY_CUDA_API(cub::DeviceReduce::Reduce, "B4 default Reduce failed",
                     input, output, n, cuda::std::plus<>{}, 0.0F, env);
}

#define B4_EXACT_BRANCH(value, type)                                           \
  if (n == value) {                                                           \
    if constexpr (B4_N_##value##_USE_DEFAULT) {                              \
      default_reduce(allocator, launch, input, output, static_cast<int>(n));  \
    } else {                                                                  \
      tuned_reduce<type>(allocator, launch, input, output, static_cast<int>(n)); \
    }                                                                         \
  }

void b4_dispatch_fp32_sum(nvbench::state& state) {
  const auto n = static_cast<std::size_t>(state.get_int64("N"));
  const double reference = analytical_reference(n);
  thrust::device_vector<float> device_input(n);
  thrust::device_vector<float> device_output(1);
  thrust::transform(thrust::make_counting_iterator<std::size_t>(0),
                    thrust::make_counting_iterator<std::size_t>(n),
                    device_input.begin(), InputValue{});
  state.add_element_count(static_cast<std::int64_t>(n));
  state.add_global_memory_reads<float>(static_cast<std::int64_t>(n));
  state.add_global_memory_writes<float>(1);
  caching_allocator_t allocator;
  state.exec(nvbench::exec_tag::gpu | nvbench::exec_tag::no_batch,
             [&](nvbench::launch& launch) {
               auto* input = thrust::raw_pointer_cast(device_input.data());
               auto* output = thrust::raw_pointer_cast(device_output.data());
               if constexpr (B4_IMPLEMENTATION == 0) {
                 default_reduce(allocator, launch, input, output, static_cast<int>(n));
               } else if constexpr (B4_IMPLEMENTATION == 1) {
                 tuned_reduce<FastTrack>(allocator, launch, input, output, static_cast<int>(n));
               } else {
                 B4_EXACT_BRANCH(256, N256)
                 else B4_EXACT_BRANCH(1024, N1024)
                 else B4_EXACT_BRANCH(4096, N4096)
                 else B4_EXACT_BRANCH(16384, N16384)
                 else B4_EXACT_BRANCH(65536, N65536)
                 else B4_EXACT_BRANCH(262144, N262144)
                 else B4_EXACT_BRANCH(1048576, N1048576)
                 else B4_EXACT_BRANCH(4194304, N4194304)
                 else B4_EXACT_BRANCH(16777216, N16777216)
                 else B4_EXACT_BRANCH(67108864, N67108864)
                 else B4_EXACT_BRANCH(268435456, N268435456)
                 else {
                   default_reduce(allocator, launch, input, output, static_cast<int>(n));
                 }
               }
             });
  float observed{};
  REDUCE_CUDA_CHECK(cudaMemcpy(&observed, thrust::raw_pointer_cast(device_output.data()),
                               sizeof(float), cudaMemcpyDeviceToHost));
  const auto correctness = reduce_harness::evaluate_correctness(
      n, observed, reference, 1.0e-4, 1.0e-5);
  if (!correctness.pass) {
    throw std::runtime_error("B4 dispatch FP32 SUM correctness failed after timed region");
  }
}

}  // namespace

NVBENCH_BENCH(b4_dispatch_fp32_sum)
    .set_name("b4_dispatch_fp32_sum")
    .add_int64_axis("N", {256, 257, 1024, 4096, 16384, 65536, 262144,
                           1048576, 4194304, 16777216, 67108864, 268435456});
