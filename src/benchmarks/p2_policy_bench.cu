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

#ifndef P2_TPB
#error "P2_TPB must be supplied by the target"
#endif
#ifndef P2_IPT
#error "P2_IPT must be supplied by the target"
#endif
#ifndef P2_VEC
#error "P2_VEC must be supplied by the target"
#endif

namespace {

using Policy = reduce_harness::FixedReducePolicySelector<
    P2_TPB, P2_IPT, P2_VEC, cub::BLOCK_REDUCE_WARP_REDUCTIONS>;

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

void p2_policy_fp32_sum(nvbench::state& state) {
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
  state.exec(nvbench::exec_tag::gpu | nvbench::exec_tag::no_batch, [&](nvbench::launch& launch) {
    auto env = cub_bench_env(allocator, launch, cuda::execution::tune(Policy{}));
    _CCCL_TRY_CUDA_API(cub::DeviceReduce::Reduce,
        "P2 Reduce failed",
        thrust::raw_pointer_cast(device_input.data()),
        thrust::raw_pointer_cast(device_output.data()),
        static_cast<int>(n),
        cuda::std::plus<>{},
        0.0F,
        env);
  });
  float observed{};
  REDUCE_CUDA_CHECK(cudaMemcpy(&observed, thrust::raw_pointer_cast(device_output.data()), sizeof(float), cudaMemcpyDeviceToHost));
  const auto correctness = reduce_harness::evaluate_correctness(n, observed, reference, 1.0e-4, 1.0e-5);
  if (!correctness.pass) throw std::runtime_error("P2 CUB policy correctness failed after timed region");
}

} // namespace

NVBENCH_BENCH(p2_policy_fp32_sum)
    .set_name("p2_cub_policy_fp32_sum")
    .add_int64_axis("N", {256, 1024, 4095, 4096, 4097, 16384, 65536, 1048576, 16777216, 268435456});
