#pragma once

#include "common/types.cuh"

#include <algorithm>
#include <cmath>

namespace reduce_harness {

inline CorrectnessResult evaluate_correctness(
    std::size_t n,
    float observed,
    double reference,
    double atol = 1.0e-3,
    double rtol = 1.0e-4) {
  CorrectnessResult result;
  result.n = n;
  result.reference = reference;
  result.observed = observed;
  result.abs_error = std::abs(static_cast<double>(observed) - reference);
  result.rel_error = result.abs_error / std::max(std::abs(reference), 1.0);
  result.atol = atol;
  result.rtol = rtol;
  result.pass = result.abs_error <= atol + rtol * std::abs(reference);
  return result;
}

}  // namespace reduce_harness
