#pragma once

#include <cuda_runtime_api.h>

#include <sstream>
#include <stdexcept>

namespace reduce_harness {

inline void cuda_check(cudaError_t status, const char* expression, const char* file, int line) {
  if (status == cudaSuccess) {
    return;
  }
  std::ostringstream message;
  message << expression << " failed at " << file << ':' << line << ": "
          << cudaGetErrorString(status);
  throw std::runtime_error(message.str());
}

}  // namespace reduce_harness

#define REDUCE_CUDA_CHECK(expr) \
  ::reduce_harness::cuda_check((expr), #expr, __FILE__, __LINE__)
