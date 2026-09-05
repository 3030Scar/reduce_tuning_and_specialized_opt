// F_final_validation/index3 CPU semantic closure only.
// This is intentionally the existing C0 teaching algorithm: one host thread,
// a serial left-to-right loop, and no algorithmic or compiler-flag search.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

std::size_t positive_size(const char* text, const char* name) {
  try {
    const auto value = std::stoull(text);
    if (value == 0 || value > std::numeric_limits<std::size_t>::max()) {
      throw std::out_of_range("range");
    }
    return static_cast<std::size_t>(value);
  } catch (...) {
    throw std::invalid_argument(std::string(name) + " must be a positive integer");
  }
}

int positive_int(const char* text, const char* name) {
  const auto value = positive_size(text, name);
  if (value > static_cast<std::size_t>(std::numeric_limits<int>::max())) {
    throw std::invalid_argument(std::string(name) + " is too large");
  }
  return static_cast<int>(value);
}

float input_value(std::size_t index) {
  return 0.5f + static_cast<float>(index % 13) * 0.03125f;
}

void print_number_array(const std::vector<float>& values) {
  for (std::size_t i = 0; i < values.size(); ++i) {
    if (i != 0) std::cout << ", ";
    std::cout << values[i];
  }
}

int run(std::size_t n, int rounds, int samples) {
  std::vector<float> host(n);
  double reference_fp64 = 0.0;
  for (std::size_t i = 0; i < n; ++i) {
    host[i] = input_value(i);
    reference_fp64 += static_cast<double>(host[i]);
  }

  // Best-effort 64 MiB eviction stays outside every timed sample.
  std::vector<unsigned char> eviction(64ULL << 20, 1);
  volatile unsigned long long eviction_sink = 0;
  const auto touch_cache = [&]() {
    for (std::size_t i = 0; i < eviction.size(); i += 64) eviction_sink += eviction[i];
  };

  // Strict Primary FP32 SUM V1 accumulator.  The serial order is preserved.
  const auto serial_reduce_fp32 = [&]() {
    float sum = 0.0f;
    for (const float value : host) sum += value;
    return sum;
  };

  // The batch size is fixed before measurement from a calibration call only.
  const auto calibration_begin = std::chrono::steady_clock::now();
  volatile float calibration_value = serial_reduce_fp32();
  const auto calibration_end = std::chrono::steady_clock::now();
  const double one_call_s = std::chrono::duration<double>(calibration_end - calibration_begin).count();
  const int batch = n <= 1024 ? std::max(1, static_cast<int>(std::ceil(0.002 / std::max(one_call_s, 1.0e-9)))) : 1;

  std::vector<std::vector<float>> all_samples;
  all_samples.reserve(rounds);
  float actual = 0.0f;
  for (int round = 0; round < rounds; ++round) {
    std::vector<float> elapsed;
    elapsed.reserve(samples);
    for (int sample = 0; sample < samples; ++sample) {
      touch_cache();
      const auto begin = std::chrono::steady_clock::now();
      float value = 0.0f;
      for (int call = 0; call < batch; ++call) value = serial_reduce_fp32();
      const auto end = std::chrono::steady_clock::now();
      actual = value; // consumed below and emitted in the record.
      elapsed.push_back(static_cast<float>(std::chrono::duration<double, std::milli>(end - begin).count() / batch));
    }
    all_samples.push_back(std::move(elapsed));
  }
  const double tolerance = 1.0e-4 + 1.0e-5 * std::abs(reference_fp64);
  const double absolute_error = std::abs(static_cast<double>(actual) - reference_fp64);
  const bool correct = absolute_error <= tolerance;

  std::cout << std::setprecision(12) << "{\n"
            << "  \"implementation\": \"C0-FP32\",\n"
            << "  \"N\": " << n << ",\n"
            << "  \"correct\": " << (correct ? "true" : "false") << ",\n"
            << "  \"host_resident\": true,\n"
            << "  \"input\": \"FP32\",\n"
            << "  \"accumulator\": \"FP32\",\n"
            << "  \"output\": \"FP32\",\n"
            << "  \"algorithm\": \"single_thread_serial_left_to_right\",\n"
            << "  \"cache_policy\": \"best_effort_64MiB_eviction_outside_timer\",\n"
            << "  \"cache_eviction_bytes\": " << eviction.size() << ",\n"
            << "  \"timer\": \"std::chrono::steady_clock_monotonic\",\n"
            << "  \"measurement_batch_K\": " << batch << ",\n"
            << "  \"reference_fp64\": " << reference_fp64 << ",\n"
            << "  \"last_actual_fp32\": " << actual << ",\n"
            << "  \"absolute_error\": " << absolute_error << ",\n"
            << "  \"tolerance\": " << tolerance << ",\n"
            << "  \"rounds_samples_ms\": [\n";
  for (std::size_t round = 0; round < all_samples.size(); ++round) {
    std::cout << "    [";
    print_number_array(all_samples[round]);
    std::cout << "]" << (round + 1 == all_samples.size() ? "\n" : ",\n");
  }
  std::cout << "  ]\n}\n";
  return correct ? 0 : 2;
}

} // namespace

int main(int argc, char** argv) {
  try {
    if (argc != 4) throw std::invalid_argument("usage: c0_fp32_serial <N> <rounds> <samples>");
    return run(positive_size(argv[1], "N"), positive_int(argv[2], "rounds"), positive_int(argv[3], "samples"));
  } catch (const std::exception& error) {
    std::cerr << "c0_fp32_serial error: " << error.what() << "\n";
    return 1;
  }
}
