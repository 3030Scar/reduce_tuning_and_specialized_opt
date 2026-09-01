#include "common/cuda_check.cuh"
#include "common/types.cuh"
#include "implementations/cub/cub_reduce_adapter.cuh"

#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <stdexcept>

int main(int argc, char** argv) {
  try {
    const std::size_t n = argc > 1 ? static_cast<std::size_t>(std::stoull(argv[1]))
                                   : (std::size_t{1} << 26);
    const double requested_seconds = argc > 2 ? std::stod(argv[2]) : 30.0;
    if (n == 0 || requested_seconds <= 0.0) {
      throw std::invalid_argument("N and duration must be positive");
    }

    const auto input = reduce_harness::make_input(n);
    reduce_harness::CubReduceAdapter adapter(input);
    REDUCE_CUDA_CHECK(cudaDeviceSynchronize());
    std::cerr << "P1_PRECONDITION_READY\n" << std::flush;

    const auto started = std::chrono::steady_clock::now();
    std::uint64_t iterations = 0;
    double elapsed = 0.0;
    do {
      for (int batch = 0; batch < 32; ++batch) {
        adapter.run();
        ++iterations;
      }
      REDUCE_CUDA_CHECK(cudaDeviceSynchronize());
      elapsed = std::chrono::duration<double>(
                    std::chrono::steady_clock::now() - started)
                    .count();
    } while (elapsed < requested_seconds);

    std::cout << "{\n"
              << "  \"implementation\": \"CUB Default\",\n"
              << "  \"datatype\": \"FP32\",\n"
              << "  \"operator\": \"SUM\",\n"
              << "  \"N\": " << n << ",\n"
              << "  \"mode\": \"repeated_execution_outside_nvbench\",\n"
              << "  \"requested_seconds\": " << std::setprecision(10)
              << requested_seconds << ",\n"
              << "  \"actual_seconds\": " << elapsed << ",\n"
              << "  \"iterations\": " << iterations << "\n"
              << "}\n";
    return EXIT_SUCCESS;
  } catch (const std::exception& error) {
    std::cerr << "reduce_precondition: " << error.what() << '\n';
    return EXIT_FAILURE;
  }
}
