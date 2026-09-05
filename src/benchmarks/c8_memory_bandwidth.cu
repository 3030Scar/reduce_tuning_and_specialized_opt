#include "common/cuda_check.cuh"

#include <cuda_runtime_api.h>

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

std::size_t parse_positive_size(const char* text, const char* name) {
  try {
    const auto value = std::stoull(text);
    if (value == 0 || value > std::numeric_limits<std::size_t>::max()) {
      throw std::out_of_range("not a positive size");
    }
    return static_cast<std::size_t>(value);
  } catch (const std::exception&) {
    throw std::invalid_argument(std::string(name) + " must be a positive integer");
  }
}

int parse_positive_int(const char* text, const char* name) {
  const auto value = parse_positive_size(text, name);
  if (value > static_cast<std::size_t>(std::numeric_limits<int>::max())) {
    throw std::invalid_argument(std::string(name) + " is too large");
  }
  return static_cast<int>(value);
}

void print_json_string(const char* value) {
  for (const char* cursor = value; *cursor != '\0'; ++cursor) {
    if (*cursor == '\\' || *cursor == '"') {
      std::cout << '\\';
    }
    std::cout << *cursor;
  }
}

}  // namespace

int main(int argc, char** argv) {
  try {
    if (argc != 4) {
      throw std::invalid_argument("usage: c8_memory_bandwidth <bytes> <warmup_repetitions> <timed_repetitions>");
    }
    const std::size_t bytes = parse_positive_size(argv[1], "bytes");
    const int warmup = parse_positive_int(argv[2], "warmup_repetitions");
    const int repetitions = parse_positive_int(argv[3], "timed_repetitions");

    cudaDeviceProp properties{};
    REDUCE_CUDA_CHECK(cudaGetDeviceProperties(&properties, 0));
    std::uint8_t* source = nullptr;
    std::uint8_t* destination = nullptr;
    cudaEvent_t start{};
    cudaEvent_t stop{};
    REDUCE_CUDA_CHECK(cudaMalloc(&source, bytes));
    REDUCE_CUDA_CHECK(cudaMalloc(&destination, bytes));
    REDUCE_CUDA_CHECK(cudaMemset(source, 0x5a, bytes));
    REDUCE_CUDA_CHECK(cudaMemset(destination, 0x00, bytes));
    REDUCE_CUDA_CHECK(cudaEventCreate(&start));
    REDUCE_CUDA_CHECK(cudaEventCreate(&stop));

    for (int iteration = 0; iteration < warmup; ++iteration) {
      REDUCE_CUDA_CHECK(cudaMemcpyAsync(destination, source, bytes, cudaMemcpyDeviceToDevice));
    }
    REDUCE_CUDA_CHECK(cudaDeviceSynchronize());

    std::vector<float> elapsed_ms;
    elapsed_ms.reserve(repetitions);
    for (int iteration = 0; iteration < repetitions; ++iteration) {
      REDUCE_CUDA_CHECK(cudaEventRecord(start));
      REDUCE_CUDA_CHECK(cudaMemcpyAsync(destination, source, bytes, cudaMemcpyDeviceToDevice));
      REDUCE_CUDA_CHECK(cudaEventRecord(stop));
      REDUCE_CUDA_CHECK(cudaEventSynchronize(stop));
      float value{};
      REDUCE_CUDA_CHECK(cudaEventElapsedTime(&value, start, stop));
      elapsed_ms.push_back(value);
    }

    // Verify both ends of the output after the final timed copy. This copy is
    // outside the timed region and checks that the D2D operation actually ran.
    std::uint8_t probes[2]{};
    REDUCE_CUDA_CHECK(cudaMemcpy(probes, destination, 1, cudaMemcpyDeviceToHost));
    REDUCE_CUDA_CHECK(cudaMemcpy(probes + 1, destination + bytes - 1, 1, cudaMemcpyDeviceToHost));
    const bool correct = probes[0] == 0x5a && probes[1] == 0x5a;

    std::sort(elapsed_ms.begin(), elapsed_ms.end());
    const float median_ms = elapsed_ms[elapsed_ms.size() / 2];
    const float min_ms = elapsed_ms.front();
    const float max_ms = elapsed_ms.back();
    const double payload_gbps = static_cast<double>(bytes) / (static_cast<double>(median_ms) * 1.0e6);
    const double aggregate_gbps = 2.0 * payload_gbps;

    std::cout << std::setprecision(12) << "{\n"
              << "  \"benchmark\": \"cudaMemcpyDeviceToDevice\",\n"
              << "  \"timed_region\": \"one cudaMemcpyAsync(..., cudaMemcpyDeviceToDevice) bracketed by CUDA events\",\n"
              << "  \"bytes_per_copy\": " << bytes << ",\n"
              << "  \"warmup_repetitions\": " << warmup << ",\n"
              << "  \"timed_repetitions\": " << repetitions << ",\n"
              << "  \"gpu_name\": \"";
    print_json_string(properties.name);
    std::cout << "\",\n"
              << "  \"device_memory_clock_khz_from_cuda\": " << properties.memoryClockRate << ",\n"
              << "  \"correct\": " << (correct ? "true" : "false") << ",\n"
              << "  \"median_gpu_time_ms\": " << median_ms << ",\n"
              << "  \"min_gpu_time_ms\": " << min_ms << ",\n"
              << "  \"max_gpu_time_ms\": " << max_ms << ",\n"
              << "  \"payload_bandwidth_gbps\": " << payload_gbps << ",\n"
              << "  \"aggregate_read_plus_write_traffic_gbps\": " << aggregate_gbps << ",\n"
              << "  \"elapsed_gpu_time_ms_samples\": [";
    for (std::size_t index = 0; index < elapsed_ms.size(); ++index) {
      if (index) {
        std::cout << ", ";
      }
      std::cout << elapsed_ms[index];
    }
    std::cout << "]\n}\n";

    REDUCE_CUDA_CHECK(cudaEventDestroy(stop));
    REDUCE_CUDA_CHECK(cudaEventDestroy(start));
    REDUCE_CUDA_CHECK(cudaFree(destination));
    REDUCE_CUDA_CHECK(cudaFree(source));
    return correct ? EXIT_SUCCESS : EXIT_FAILURE;
  } catch (const std::exception& error) {
    std::cerr << "c8_memory_bandwidth: " << error.what() << '\n';
    return EXIT_FAILURE;
  }
}
