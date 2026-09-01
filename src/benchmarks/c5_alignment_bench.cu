#include "c5_alignment_config.h"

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

static_assert(C5_INPUT_OFFSET >= 0 && C5_INPUT_OFFSET <= 3,
              "C5 offset must be in the decision-authorized range [0,3]");
static_assert(C5_IMPLEMENTATION == 0 || C5_IMPLEMENTATION == 1,
              "C5 implementation is CUB Default (0) or frozen Fast-Track (1)");

constexpr cub::BlockReduceAlgorithm algorithm_from_macro(int value) {
  return value == 0 ? cub::BLOCK_REDUCE_WARP_REDUCTIONS
                    : cub::BLOCK_REDUCE_RAKING_COMMUTATIVE_ONLY;
}

constexpr cub::CacheLoadModifier load_from_macro(int value) {
  return value == 0 ? cub::LOAD_DEFAULT : cub::LOAD_LDG;
}

using FastTrack = reduce_harness::PassAwareReducePolicySelector<
    C5_FAST_TPB, C5_FAST_IPT, C5_FAST_VEC,
    algorithm_from_macro(C5_FAST_ALGORITHM), load_from_macro(C5_FAST_LOAD),
    C5_FAST_TPB, C5_FAST_IPT, C5_FAST_VEC,
    algorithm_from_macro(C5_FAST_ALGORITHM), load_from_macro(C5_FAST_LOAD)>;

struct InputValue {
  __host__ __device__ float operator()(std::size_t index) const {
    return static_cast<float>(static_cast<int>(index % 17) - 8) * 0.125F;
  }
};

double analytical_reference(std::size_t n) {
  double result = 0.0;
  for (std::size_t index = C5_INPUT_OFFSET; index < C5_INPUT_OFFSET + n; ++index) {
    result += static_cast<double>(InputValue{}(index));
  }
  return result;
}

void c5_alignment_fp32_sum(nvbench::state& state) {
  const auto n = static_cast<std::size_t>(state.get_int64("N"));
  const double reference = analytical_reference(n);
  thrust::device_vector<float> device_input(n + 3);
  thrust::device_vector<float> device_output(1);
  thrust::transform(thrust::make_counting_iterator<std::size_t>(0),
                    thrust::make_counting_iterator<std::size_t>(n + 3),
                    device_input.begin(), InputValue{});
  auto* input = thrust::raw_pointer_cast(device_input.data()) + C5_INPUT_OFFSET;
  auto* output = thrust::raw_pointer_cast(device_output.data());

  state.add_element_count(static_cast<std::int64_t>(n));
  state.add_global_memory_reads<float>(static_cast<std::int64_t>(n));
  state.add_global_memory_writes<float>(1);
  caching_allocator_t allocator;
  state.exec(nvbench::exec_tag::gpu | nvbench::exec_tag::no_batch,
             [&](nvbench::launch& launch) {
               if constexpr (C5_IMPLEMENTATION == 0) {
                 auto env = cub_bench_env(allocator, launch);
                 _CCCL_TRY_CUDA_API(cub::DeviceReduce::Reduce, "C5 default Reduce failed",
                                    input, output, static_cast<int>(n), cuda::std::plus<>{}, 0.0F, env);
               } else {
                 auto env = cub_bench_env(allocator, launch, cuda::execution::tune(FastTrack{}));
                 _CCCL_TRY_CUDA_API(cub::DeviceReduce::Reduce, "C5 Fast-Track Reduce failed",
                                    input, output, static_cast<int>(n), cuda::std::plus<>{}, 0.0F, env);
               }
             });

  float observed{};
  REDUCE_CUDA_CHECK(cudaMemcpy(&observed, output, sizeof(float), cudaMemcpyDeviceToHost));
  const auto correctness = reduce_harness::evaluate_correctness(
      n, observed, reference, 1.0e-4, 1.0e-5);
  if (!correctness.pass) {
    throw std::runtime_error("C5 alignment FP32 SUM correctness failed after timed region");
  }
}

}  // namespace

NVBENCH_BENCH(c5_alignment_fp32_sum)
    .set_name("c5_alignment_fp32_sum")
    .add_int64_axis("N", {1048576, 16777216, 268435456});
