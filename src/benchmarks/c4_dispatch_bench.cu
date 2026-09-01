#include "c4_dispatch_config.h"

#include "common/benchmark_common.cuh"
#include "common/cuda_check.cuh"
#include "implementations/cub/cub_policy_selector.cuh"

#include <cub/device/device_reduce.cuh>
#include <cuda/__execution/tune.h>
#include <cuda/std/functional>
#include <nvbench_helper.cuh>
#include <thrust/device_ptr.h>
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

template <int Tpb, int Ipt, int Vec, int Algorithm, int Load>
using TiedPolicy = reduce_harness::PassAwareReducePolicySelector<
    Tpb, Ipt, Vec, algorithm_from_macro(Algorithm), load_from_macro(Load),
    Tpb, Ipt, Vec, algorithm_from_macro(Algorithm), load_from_macro(Load)>;

using ExtendedLargeBest = TiedPolicy<C4_EXTENDED_TPB, C4_EXTENDED_IPT,
                                    C4_EXTENDED_VEC, C4_EXTENDED_ALGORITHM,
                                    C4_EXTENDED_LOAD>;
using OfficialLeader = TiedPolicy<C4_OFFICIAL_TPB, C4_OFFICIAL_IPT,
                                  C4_OFFICIAL_VEC, C4_OFFICIAL_ALGORITHM,
                                  C4_OFFICIAL_LOAD>;
using FastTrack = TiedPolicy<C4_FAST_TPB, C4_FAST_IPT, C4_FAST_VEC,
                             C4_FAST_ALGORITHM, C4_FAST_LOAD>;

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
  _CCCL_TRY_CUDA_API(cub::DeviceReduce::Reduce, "C4 tuned Reduce failed", input,
                     output, n, cuda::std::plus<>{}, 0.0F, env);
}

void default_reduce(caching_allocator_t& allocator, nvbench::launch& launch,
                    float* input, float* output, int n) {
  auto env = cub_bench_env(allocator, launch);
  _CCCL_TRY_CUDA_API(cub::DeviceReduce::Reduce, "C4 default Reduce failed", input,
                     output, n, cuda::std::plus<>{}, 0.0F, env);
}

void c4_dispatch_fp32_sum(nvbench::state& state) {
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
               if constexpr (C4_IMPLEMENTATION == 0) {
                 default_reduce(allocator, launch, input, output, static_cast<int>(n));
               } else if constexpr (C4_IMPLEMENTATION == 1) {
                 tuned_reduce<FastTrack>(allocator, launch, input, output, static_cast<int>(n));
               } else if constexpr (C4_IMPLEMENTATION == 2) {
                 if (n <= 1024) {
                   tuned_reduce<ExtendedLargeBest>(allocator, launch, input, output, static_cast<int>(n));
                 } else {
                   default_reduce(allocator, launch, input, output, static_cast<int>(n));
                 }
               } else if constexpr (C4_IMPLEMENTATION == 3) {
                 if (n <= 1024) {
                   tuned_reduce<ExtendedLargeBest>(allocator, launch, input, output, static_cast<int>(n));
                 } else if (n <= 4096) {
                   default_reduce(allocator, launch, input, output, static_cast<int>(n));
                 } else {
                   tuned_reduce<OfficialLeader>(allocator, launch, input, output, static_cast<int>(n));
                 }
               } else {
                 static_assert(C4_IMPLEMENTATION >= 0 && C4_IMPLEMENTATION <= 3,
                               "C4_IMPLEMENTATION must be 0..3");
               }
             });

  float observed{};
  REDUCE_CUDA_CHECK(cudaMemcpy(&observed, thrust::raw_pointer_cast(device_output.data()),
                               sizeof(float), cudaMemcpyDeviceToHost));
  const auto correctness = reduce_harness::evaluate_correctness(
      n, observed, reference, 1.0e-4, 1.0e-5);
  if (!correctness.pass) {
    throw std::runtime_error("C4 dispatch FP32 SUM correctness failed after timed region");
  }
}

}  // namespace

NVBENCH_BENCH(c4_dispatch_fp32_sum)
    .set_name("c4_dispatch_fp32_sum")
    .add_int64_axis("N", {256, 1023, 1024, 1025, 2048, 4095, 4096, 4097,
                           8192, 16384, 65536, 262144, 1048576, 4194304,
                           16777216, 67108864, 268435456});
