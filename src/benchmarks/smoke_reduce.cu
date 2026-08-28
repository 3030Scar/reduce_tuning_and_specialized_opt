#include "common/benchmark_common.cuh"
#include "implementations/cub/cub_reduce_adapter.cuh"

#include <cstdlib>
#include <iostream>

int main() {
  try {
    constexpr std::size_t n = 4096;
    const auto input = reduce_harness::make_input(n);
    reduce_harness::CubReduceAdapter adapter(input);
    adapter.run();
    const auto result = reduce_harness::evaluate_correctness(
        n, adapter.read_output(), reduce_harness::host_reference(input));
    std::cout << "CUB Default FP32 SUM smoke: " << (result.pass ? "PASS" : "FAIL")
              << " (N=" << n << ")\n";
    return result.pass ? EXIT_SUCCESS : EXIT_FAILURE;
  } catch (const std::exception& error) {
    std::cerr << "reduce_smoke: " << error.what() << '\n';
    return EXIT_FAILURE;
  }
}
