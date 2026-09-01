#pragma once

#include "common/benchmark_common.cuh"
#include "implementations/cub/cub_policy_selector.cuh"

#include <nvbench/nvbench.cuh>

#include <nvbench_helper.cuh>

#include <cuda_runtime.h>
#include <cuda/std/functional>

#include <cstddef>
#include <stdexcept>
#include <string>

namespace reduce_harness {

using float_t = float;

// Shared body for every (TPB,IPT,VEC) NTTP instantiation. Shared between the
// frozen 50-variant Stage A bench (cub_reduce_tuning_bench.cu) and the P2-4
// boundary probe bench (cub_reduce_boundary_probe_bench.cu) so the CUDA path,
// correctness gate, and summary tags are byte-for-byte identical across the
// in-grid sweep and the out-of-grid boundary expansion.
template <int TPB, int IPT, int VEC>
void run_variant(nvbench::state& state, std::size_t n) {
  const auto input = make_input(n);
  const double reference = host_reference(input);

  float_t* d_in = nullptr;
  float_t* d_out = nullptr;
  if (const auto err = cudaMalloc(reinterpret_cast<void**>(&d_in), n * sizeof(float_t));
      err != cudaSuccess) {
    throw std::runtime_error(std::string("cudaMalloc d_in failed: ") + cudaGetErrorString(err));
  }
  if (const auto err = cudaMalloc(reinterpret_cast<void**>(&d_out), sizeof(float_t));
      err != cudaSuccess) {
    cudaFree(d_in);
    throw std::runtime_error(std::string("cudaMalloc d_out failed: ") + cudaGetErrorString(err));
  }
  if (const auto err = cudaMemcpy(
          d_in, input.data(), n * sizeof(float_t), cudaMemcpyHostToDevice);
      err != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(std::string("cudaMemcpy d_in failed: ") + cudaGetErrorString(err));
  }

  state.add_element_count(n);
  state.add_global_memory_reads<float_t>(n);
  state.add_global_memory_writes<float_t>(1);

  caching_allocator_t alloc;
  state.exec(
    nvbench::exec_tag::gpu | nvbench::exec_tag::no_batch,
    [&](nvbench::launch& launch) {
      const auto env = cub_bench_env(
        alloc,
        launch,
        cuda::execution::tune(CubTunedPolicySelector<TPB, IPT, VEC>{}));
      const auto err = cub::DeviceReduce::Reduce(
        d_in,
        d_out,
        static_cast<std::int32_t>(n),
        cuda::std::plus<>{},
        float_t{0.0F},
        env);
      if (err != cudaSuccess) {
        throw std::runtime_error(std::string("cub::DeviceReduce::Reduce failed: ")
          + cudaGetErrorString(err));
      }
    });

  float_t observed = 0.0F;
  if (const auto err = cudaStreamSynchronize(nullptr); err != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(
      std::string("cudaStreamSynchronize failed: ") + cudaGetErrorString(err));
  }
  if (const auto err = cudaMemcpy(&observed, d_out, sizeof(float_t), cudaMemcpyDeviceToHost);
      err != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(
      std::string("cudaMemcpy d_out readback failed: ") + cudaGetErrorString(err));
  }

  cudaFree(d_in);
  cudaFree(d_out);

  const auto correctness = evaluate_correctness(n, observed, reference);
  if (!correctness.pass) {
    throw std::runtime_error(
      "CUB tuning correctness failed for TPB=" + std::to_string(TPB) + " IPT=" + std::to_string(IPT)
      + " VEC=" + std::to_string(VEC) + " N=" + std::to_string(n)
      + " observed=" + std::to_string(observed) + " reference=" + std::to_string(reference));
  }
}

// P2C Stage C pass-aware body (decision_P2C.md §2/§3): identical CUDA path,
// correctness gate, and summary tags as run_variant, but with a six-NTTP
// CubPassAwarePolicySelector so the multi_tile and single_tile passes are
// configured independently. Shared by the Stage C coordinate/staged bench
// (cub_reduce_passaware_bench.cu) so every declared (multi,single) pair goes
// through the exact same harness.
template <int MTPB, int MIPT, int MVEC, int STPB, int SIPT, int SVEC>
void run_passaware_variant(nvbench::state& state, std::size_t n) {
  const auto input = make_input(n);
  const double reference = host_reference(input);

  float_t* d_in = nullptr;
  float_t* d_out = nullptr;
  if (const auto err = cudaMalloc(reinterpret_cast<void**>(&d_in), n * sizeof(float_t));
      err != cudaSuccess) {
    throw std::runtime_error(std::string("cudaMalloc d_in failed: ") + cudaGetErrorString(err));
  }
  if (const auto err = cudaMalloc(reinterpret_cast<void**>(&d_out), sizeof(float_t));
      err != cudaSuccess) {
    cudaFree(d_in);
    throw std::runtime_error(std::string("cudaMalloc d_out failed: ") + cudaGetErrorString(err));
  }
  if (const auto err = cudaMemcpy(
          d_in, input.data(), n * sizeof(float_t), cudaMemcpyHostToDevice);
      err != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(std::string("cudaMemcpy d_in failed: ") + cudaGetErrorString(err));
  }

  state.add_element_count(n);
  state.add_global_memory_reads<float_t>(n);
  state.add_global_memory_writes<float_t>(1);

  caching_allocator_t alloc;
  state.exec(
    nvbench::exec_tag::gpu | nvbench::exec_tag::no_batch,
    [&](nvbench::launch& launch) {
      const auto env = cub_bench_env(
        alloc,
        launch,
        cuda::execution::tune(
          CubPassAwarePolicySelector<MTPB, MIPT, MVEC, STPB, SIPT, SVEC>{}));
      const auto err = cub::DeviceReduce::Reduce(
        d_in,
        d_out,
        static_cast<std::int32_t>(n),
        cuda::std::plus<>{},
        float_t{0.0F},
        env);
      if (err != cudaSuccess) {
        throw std::runtime_error(std::string("cub::DeviceReduce::Reduce failed: ")
          + cudaGetErrorString(err));
      }
    });

  float_t observed = 0.0F;
  if (const auto err = cudaStreamSynchronize(nullptr); err != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(
      std::string("cudaStreamSynchronize failed: ") + cudaGetErrorString(err));
  }
  if (const auto err = cudaMemcpy(&observed, d_out, sizeof(float_t), cudaMemcpyDeviceToHost);
      err != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(
      std::string("cudaMemcpy d_out readback failed: ") + cudaGetErrorString(err));
  }

  cudaFree(d_in);
  cudaFree(d_out);

  const auto correctness = evaluate_correctness(n, observed, reference);
  if (!correctness.pass) {
    throw std::runtime_error(
      "CUB pass-aware correctness failed for multi=(TPB=" + std::to_string(MTPB)
      + " IPT=" + std::to_string(MIPT) + " VEC=" + std::to_string(MVEC) + ") single=(TPB="
      + std::to_string(STPB) + " IPT=" + std::to_string(SIPT) + " VEC=" + std::to_string(SVEC)
      + ") N=" + std::to_string(n) + " observed=" + std::to_string(observed)
      + " reference=" + std::to_string(reference));
  }
}

}  // namespace reduce_harness
