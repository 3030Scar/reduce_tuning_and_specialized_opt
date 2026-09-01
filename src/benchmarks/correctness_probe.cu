#include "common/cuda_check.cuh"
#include "implementations/cub/cub_policy_selector.cuh"

#include <cub/device/device_reduce.cuh>
#include <cuda/__execution/tune.h>
#include <cuda/std/functional>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

constexpr double kRtol = 1.0e-5;
constexpr double kAtol = 1.0e-4;

std::uint64_t splitmix64(std::uint64_t value) {
  value += 0x9e3779b97f4a7c15ULL;
  value = (value ^ (value >> 30U)) * 0xbf58476d1ce4e5b9ULL;
  value = (value ^ (value >> 27U)) * 0x94d049bb133111ebULL;
  return value ^ (value >> 31U);
}

float make_value(std::size_t index, std::uint64_t seed, const std::string& distribution) {
  const std::uint64_t bits = splitmix64(static_cast<std::uint64_t>(index) ^ seed);
  const std::uint32_t fraction = static_cast<std::uint32_t>(bits >> 40U);
  if (distribution == "uniform_positive") {
    return static_cast<float>(fraction + 1U) / 16777216.0F;
  }
  const float signed_unit =
      (static_cast<float>(fraction) - 8388608.0F) / 8388608.0F;
  if (distribution == "uniform_signed") {
    return signed_unit;
  }
  if (distribution == "signed_mixed_magnitude") {
    const int exponent = static_cast<int>((bits >> 16U) % 25U) - 12;
    const float magnitude = 0.5F +
                            static_cast<float>((bits >> 24U) & 0x7fffffU) /
                                16777216.0F;
    return std::ldexp((bits & 1U) == 0U ? magnitude : -magnitude, exponent);
  }
  throw std::invalid_argument("unknown distribution: " + distribution);
}

std::vector<float> make_input(
    std::size_t n,
    std::uint64_t seed,
    const std::string& distribution) {
  std::vector<float> values(n);
  for (std::size_t index = 0; index < n; ++index) {
    values[index] = make_value(index, seed, distribution);
  }
  return values;
}

double neumaier_sum(const std::vector<float>& values, bool absolute) {
  double sum = 0.0;
  double correction = 0.0;
  for (const float raw_value : values) {
    const double value = absolute ? std::abs(static_cast<double>(raw_value))
                                  : static_cast<double>(raw_value);
    const double next = sum + value;
    if (std::abs(sum) >= std::abs(value)) {
      correction += (sum - next) + value;
    } else {
      correction += (value - next) + sum;
    }
    sum = next;
  }
  return sum + correction;
}

class DeviceBuffers {
 public:
  explicit DeviceBuffers(const std::vector<float>& input) : n_(input.size()) {
    REDUCE_CUDA_CHECK(cudaMalloc(reinterpret_cast<void**>(&input_), n_ * sizeof(float)));
    REDUCE_CUDA_CHECK(cudaMalloc(reinterpret_cast<void**>(&output_), sizeof(float)));
    REDUCE_CUDA_CHECK(cudaMemcpy(
        input_, input.data(), n_ * sizeof(float), cudaMemcpyHostToDevice));
  }

  ~DeviceBuffers() {
    cudaFree(output_);
    cudaFree(input_);
  }

  DeviceBuffers(const DeviceBuffers&) = delete;
  DeviceBuffers& operator=(const DeviceBuffers&) = delete;

  float* input() const { return input_; }
  float* output() const { return output_; }
  int size() const { return static_cast<int>(n_); }

  float read_output() const {
    float value = 0.0F;
    REDUCE_CUDA_CHECK(cudaMemcpy(&value, output_, sizeof(float), cudaMemcpyDeviceToHost));
    return value;
  }

 private:
  std::size_t n_{};
  float* input_{};
  float* output_{};
};

float run_default(const DeviceBuffers& buffers) {
  std::size_t temporary_bytes = 0;
  REDUCE_CUDA_CHECK(cub::DeviceReduce::Reduce(
      nullptr,
      temporary_bytes,
      buffers.input(),
      buffers.output(),
      buffers.size(),
      cuda::std::plus<>{},
      0.0F));
  void* temporary = nullptr;
  REDUCE_CUDA_CHECK(cudaMalloc(&temporary, temporary_bytes));
  const cudaError_t status = cub::DeviceReduce::Reduce(
      temporary,
      temporary_bytes,
      buffers.input(),
      buffers.output(),
      buffers.size(),
      cuda::std::plus<>{},
      0.0F);
  cudaFree(temporary);
  REDUCE_CUDA_CHECK(status);
  REDUCE_CUDA_CHECK(cudaDeviceSynchronize());
  return buffers.read_output();
}

template <typename Selector>
float run_tuned(const DeviceBuffers& buffers, Selector selector) {
  REDUCE_CUDA_CHECK(cub::DeviceReduce::Reduce(
      buffers.input(),
      buffers.output(),
      buffers.size(),
      cuda::std::plus<>{},
      0.0F,
      cuda::execution::tune(selector)));
  REDUCE_CUDA_CHECK(cudaDeviceSynchronize());
  return buffers.read_output();
}

struct CaseResult {
  std::size_t n{};
  std::uint64_t seed{};
  std::string distribution;
  std::string policy;
  double reference{};
  float observed{};
  double abs_error{};
  double relative_error{};
  double sum_abs_input{};
  double normalized_error{};
  bool reference_near_zero{};
  bool pass{};
};

CaseResult evaluate(
    std::size_t n,
    std::uint64_t seed,
    const std::string& distribution,
    const std::string& policy,
    double reference,
    double sum_abs_input,
    float observed) {
  const double abs_error = std::abs(static_cast<double>(observed) - reference);
  const bool near_zero = std::abs(reference) <= 1.0e-12 * std::max(sum_abs_input, 1.0);
  const double relative_error =
      abs_error / std::max(std::abs(reference), std::numeric_limits<double>::min());
  const double normalized_error =
      abs_error / std::max(sum_abs_input, std::numeric_limits<double>::min());
  return {
      n,
      seed,
      distribution,
      policy,
      reference,
      observed,
      abs_error,
      relative_error,
      sum_abs_input,
      normalized_error,
      near_zero,
      abs_error <= kAtol + kRtol * std::abs(reference)};
}

void write_case(const CaseResult& result, bool trailing_comma) {
  std::cout << "    {\"N\": " << result.n << ", \"seed\": " << result.seed
            << ", \"distribution\": \"" << result.distribution
            << "\", \"policy\": \"" << result.policy
            << "\", \"reference\": " << std::setprecision(17) << result.reference
            << ", \"observed\": " << std::setprecision(10) << result.observed
            << ", \"abs_error\": " << std::setprecision(17) << result.abs_error
            << ", \"relative_error\": " << result.relative_error
            << ", \"sum_abs_input\": " << result.sum_abs_input
            << ", \"normalized_error\": " << result.normalized_error
            << ", \"reference_near_zero\": "
            << (result.reference_near_zero ? "true" : "false")
            << ", \"status\": \"" << (result.pass ? "PASS" : "FAIL") << "\"}"
            << (trailing_comma ? ",\n" : "\n");
}

}  // namespace

int main(int argc, char** argv) {
  try {
    std::vector<std::size_t> sizes{
        256, 4095, 4096, 4097, 65536, 1048576, 16777216};
    if (argc > 1) {
      sizes.clear();
      for (int index = 1; index < argc; ++index) {
        sizes.push_back(static_cast<std::size_t>(std::stoull(argv[index])));
      }
    }
    const std::vector<std::uint64_t> seeds{1701, 2903, 4139};
    const std::vector<std::string> distributions{
        "uniform_positive", "uniform_signed", "signed_mixed_magnitude"};
    const std::size_t case_count = sizes.size() * seeds.size() * distributions.size() * 3;

    std::cout << "{\n"
              << "  \"semantic\": \"FP32_SUM_run_to_run\",\n"
              << "  \"reference_method\": \"FP64_Neumaier\",\n"
              << "  \"tolerance_status\": \"PROVISIONAL_NOT_FINAL\",\n"
              << "  \"rtol\": " << kRtol << ",\n"
              << "  \"atol\": " << kAtol << ",\n"
              << "  \"distribution_definitions\": {\n"
              << "    \"uniform_positive\": \"deterministic splitmix64-derived FP32 values in (0,1]\",\n"
              << "    \"uniform_signed\": \"deterministic splitmix64-derived FP32 values in [-1,1)\",\n"
              << "    \"signed_mixed_magnitude\": \"deterministic signed FP32 mantissa in [0.5,1) with binary exponent in [-12,12]\"\n"
              << "  },\n"
              << "  \"cases\": [\n";

    std::size_t emitted = 0;
    bool all_pass = true;
    for (const std::size_t n : sizes) {
      for (const std::uint64_t seed : seeds) {
        for (const std::string& distribution : distributions) {
          const auto input = make_input(n, seed, distribution);
          const double reference = neumaier_sum(input, false);
          const double sum_abs_input = neumaier_sum(input, true);
          DeviceBuffers buffers(input);

          const CaseResult results[] = {
              evaluate(
                  n,
                  seed,
                  distribution,
                  "P0_CUB_DEFAULT",
                  reference,
                  sum_abs_input,
                  run_default(buffers)),
              evaluate(
                  n,
                  seed,
                  distribution,
                  "P1_ALT_WARP",
                  reference,
                  sum_abs_input,
                  run_tuned(buffers, reduce_harness::P1AltWarpPolicy{})),
              evaluate(
                  n,
                  seed,
                  distribution,
                  "P1_ALT_RAKING",
                  reference,
                  sum_abs_input,
                  run_tuned(buffers, reduce_harness::P1AltRakingPolicy{}))};
          for (const CaseResult& result : results) {
            ++emitted;
            all_pass = all_pass && result.pass;
            write_case(result, emitted != case_count);
          }
        }
      }
    }
    std::cout << "  ],\n  \"status\": \"" << (all_pass ? "PASS" : "FAIL")
              << "\"\n}\n";
    return all_pass ? EXIT_SUCCESS : EXIT_FAILURE;
  } catch (const std::exception& error) {
    std::cerr << "correctness_probe: " << error.what() << '\n';
    return EXIT_FAILURE;
  }
}
