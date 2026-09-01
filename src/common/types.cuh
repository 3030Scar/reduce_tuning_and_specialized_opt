#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace reduce_harness {

struct CorrectnessResult {
  std::size_t n{};
  double reference{};
  float observed{};
  double abs_error{};
  double rel_error{};
  double atol{1.0e-4};
  double rtol{1.0e-5};
  bool pass{};
  std::string tolerance_status{"FP32_SUM_V1_FROZEN"};
};

inline std::vector<float> make_input(std::size_t n) {
  std::vector<float> values(n);
  for (std::size_t i = 0; i < n; ++i) {
    values[i] = static_cast<float>(static_cast<int>(i % 17) - 8) * 0.125F;
  }
  return values;
}

inline double host_reference(const std::vector<float>& values) {
  double result = 0.0;
  for (const float value : values) {
    result += static_cast<double>(value);
  }
  return result;
}

}  // namespace reduce_harness
