#include "common/benchmark_common.cuh"
#include "implementations/cub/cub_reduce_adapter.cuh"

#include <nvbench/nvbench.cuh>

#include <cstdint>
#include <stdexcept>

namespace {

void cub_reduce_fp32_sum(nvbench::state& state) {
  const auto n = static_cast<std::size_t>(state.get_int64("N"));
  const auto input = reduce_harness::make_input(n);
  const double reference = reduce_harness::host_reference(input);
  reduce_harness::CubReduceAdapter adapter(input);

  state.add_element_count(static_cast<std::int64_t>(n));
  state.add_global_memory_reads<float>(static_cast<std::int64_t>(n));
  state.add_global_memory_writes<float>(1);

  state.exec(
      nvbench::exec_tag::gpu | nvbench::exec_tag::no_batch,
      [&](nvbench::launch& launch) { adapter.run(launch.get_stream()); });

  const auto correctness =
      reduce_harness::evaluate_correctness(n, adapter.read_output(), reference);
  if (!correctness.pass) {
    throw std::runtime_error("CUB FP32 SUM correctness failed after timed region");
  }
}

}  // namespace

NVBENCH_BENCH(cub_reduce_fp32_sum)
    .set_name("cub_reduce_project_fp32_sum_default")
    .add_int64_axis("N", {4096, 65536, 1048576});
