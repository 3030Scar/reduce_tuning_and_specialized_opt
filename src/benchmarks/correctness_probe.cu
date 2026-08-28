#include "common/benchmark_common.cuh"
#include "implementations/cub/cub_reduce_adapter.cuh"

#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <vector>

int main(int argc, char** argv) {
  try {
    std::vector<std::size_t> sizes{4096, 65536, 1048576};
    if (argc > 1) {
      sizes.clear();
      for (int i = 1; i < argc; ++i) {
        sizes.push_back(static_cast<std::size_t>(std::stoull(argv[i])));
      }
    }

    bool all_pass = true;
    std::cout << "{\n  \"semantic\": \"FP32_SUM_run_to_run\",\n"
              << "  \"tolerance_status\": \"P1_PENDING\",\n"
              << "  \"rtol\": 0.0001,\n  \"atol\": 0.001,\n  \"cases\": [\n";
    for (std::size_t index = 0; index < sizes.size(); ++index) {
      const auto n = sizes[index];
      const auto input = reduce_harness::make_input(n);
      const double reference = reduce_harness::host_reference(input);
      reduce_harness::CubReduceAdapter adapter(input);
      adapter.run();
      const auto result =
          reduce_harness::evaluate_correctness(n, adapter.read_output(), reference);
      all_pass = all_pass && result.pass;
      std::cout << "    {\"N\": " << n << ", \"observed\": "
                << std::setprecision(10) << result.observed << ", \"reference\": "
                << std::setprecision(17) << result.reference << ", \"abs_error\": "
                << result.abs_error << ", \"rel_error\": " << result.rel_error
                << ", \"status\": \"" << (result.pass ? "PASS" : "FAIL") << "\"}"
                << (index + 1 == sizes.size() ? "\n" : ",\n");
    }
    std::cout << "  ],\n  \"status\": \"" << (all_pass ? "PASS" : "FAIL")
              << "\"\n}\n";
    return all_pass ? EXIT_SUCCESS : EXIT_FAILURE;
  } catch (const std::exception& error) {
    std::cerr << "correctness_probe: " << error.what() << '\n';
    return EXIT_FAILURE;
  }
}
