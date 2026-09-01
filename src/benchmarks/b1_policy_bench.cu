#include "b1_policy_config.h"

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

#ifndef B1_NOMINAL_TPB
#error "B1_NOMINAL_TPB must be supplied by generated b1_policy_config.h"
#endif
#ifndef B1_NOMINAL_IPT
#error "B1_NOMINAL_IPT must be supplied by generated b1_policy_config.h"
#endif
#ifndef B1_IPV_POW2
#error "B1_IPV_POW2 must be supplied by generated b1_policy_config.h"
#endif

namespace {

constexpr int kVecSize = 1 << B1_IPV_POW2;
constexpr auto kResolved = cub::detail::scale_mem_bound(
    B1_NOMINAL_TPB, B1_NOMINAL_IPT, static_cast<int>(sizeof(float)));

static_assert(kResolved.threads_per_block == B1_RESOLVED_TPB);
static_assert(kResolved.items_per_thread == B1_RESOLVED_IPT);

using Policy = reduce_harness::OfficialFp32SumPolicySelector<
    B1_NOMINAL_TPB, B1_NOMINAL_IPT, kVecSize>;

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

void b1_official_policy_fp32_sum(nvbench::state& state) {
  const auto n = static_cast<std::size_t>(state.get_int64("N"));
  const double reference = analytical_reference(n);
  thrust::device_vector<float> device_input(n);
  thrust::device_vector<float> device_output(1);
  thrust::transform(
      thrust::make_counting_iterator<std::size_t>(0),
      thrust::make_counting_iterator<std::size_t>(n),
      device_input.begin(),
      InputValue{});

  state.add_element_count(static_cast<std::int64_t>(n));
  state.add_global_memory_reads<float>(static_cast<std::int64_t>(n));
  state.add_global_memory_writes<float>(1);
  caching_allocator_t allocator;
  state.exec(
      nvbench::exec_tag::gpu | nvbench::exec_tag::no_batch,
      [&](nvbench::launch& launch) {
        auto env = cub_bench_env(
            allocator, launch, cuda::execution::tune(Policy{}));
        _CCCL_TRY_CUDA_API(
            cub::DeviceReduce::Reduce,
            "B1 official-policy Reduce failed",
            thrust::raw_pointer_cast(device_input.data()),
            thrust::raw_pointer_cast(device_output.data()),
            static_cast<int>(n),
            cuda::std::plus<>{},
            0.0F,
            env);
      });

  float observed{};
  REDUCE_CUDA_CHECK(cudaMemcpy(
      &observed,
      thrust::raw_pointer_cast(device_output.data()),
      sizeof(float),
      cudaMemcpyDeviceToHost));
  const auto correctness = reduce_harness::evaluate_correctness(
      n, observed, reference, 1.0e-4, 1.0e-5);
  if (!correctness.pass) {
    throw std::runtime_error(
        "B1 official-policy FP32 SUM correctness failed after timed region");
  }
}

}  // namespace

NVBENCH_BENCH(b1_official_policy_fp32_sum)
    .set_name("b1_official_policy_fp32_sum")
    .add_int64_axis(
        "N",
        {256,
         1024,
         4096,
         16384,
         65536,
         262144,
         1048576,
         4194304,
         16777216,
         67108864,
         268435456});
