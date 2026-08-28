#pragma once

#include "common/cuda_check.cuh"

#include <cub/device/device_reduce.cuh>
#include <cuda/std/functional>

#include <cstddef>
#include <utility>
#include <vector>

namespace reduce_harness {

class CubReduceAdapter {
 public:
  explicit CubReduceAdapter(const std::vector<float>& host_input) : n_(host_input.size()) {
    REDUCE_CUDA_CHECK(cudaMalloc(reinterpret_cast<void**>(&d_input_), n_ * sizeof(float)));
    REDUCE_CUDA_CHECK(cudaMalloc(reinterpret_cast<void**>(&d_output_), sizeof(float)));
    REDUCE_CUDA_CHECK(cudaMemcpy(
        d_input_, host_input.data(), n_ * sizeof(float), cudaMemcpyHostToDevice));

    REDUCE_CUDA_CHECK(cub::DeviceReduce::Reduce(
        nullptr,
        temporary_storage_bytes_,
        d_input_,
        d_output_,
        static_cast<int>(n_),
        cuda::std::plus<>{},
        0.0F));
    REDUCE_CUDA_CHECK(cudaMalloc(&d_temporary_storage_, temporary_storage_bytes_));
  }

  ~CubReduceAdapter() {
    cudaFree(d_temporary_storage_);
    cudaFree(d_output_);
    cudaFree(d_input_);
  }

  CubReduceAdapter(const CubReduceAdapter&) = delete;
  CubReduceAdapter& operator=(const CubReduceAdapter&) = delete;

  void run(cudaStream_t stream = nullptr) {
    REDUCE_CUDA_CHECK(cub::DeviceReduce::Reduce(
        d_temporary_storage_,
        temporary_storage_bytes_,
        d_input_,
        d_output_,
        static_cast<int>(n_),
        cuda::std::plus<>{},
        0.0F,
        stream));
  }

  float read_output(cudaStream_t stream = nullptr) const {
    float output = 0.0F;
    REDUCE_CUDA_CHECK(cudaMemcpyAsync(
        &output, d_output_, sizeof(float), cudaMemcpyDeviceToHost, stream));
    REDUCE_CUDA_CHECK(cudaStreamSynchronize(stream));
    return output;
  }

  [[nodiscard]] std::size_t size() const { return n_; }
  [[nodiscard]] std::size_t temporary_storage_bytes() const {
    return temporary_storage_bytes_;
  }

 private:
  std::size_t n_{};
  float* d_input_{};
  float* d_output_{};
  void* d_temporary_storage_{};
  std::size_t temporary_storage_bytes_{};
};

}  // namespace reduce_harness
