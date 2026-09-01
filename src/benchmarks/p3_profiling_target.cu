// P3 profiling gate target (decision_P3.md §3.1).
//
// Single-kernel launch entry for Nsight Compute 2026.x. Invokes
// cub::DeviceReduce::Reduce exactly once per process launch so ncu can
// profile that one kernel in isolation (default launch-replay; no
// clock-control dependency).
//
// Three implementations (decision_P3.md §3.1):
//   B0 : --impl default                  env: stream + mr, no tune (CUB Default)
//   B1 : --tpb 768 --ipt 7  --vec 2      v30 (768,7,2)   [tuned]
//   B2 : --tpb 768 --ipt 8  --vec 4      (768,8,4)       [tuned]
//
// Args:
//   --impl default            (default CUB policy, no tune)
//   --tpb N --ipt N --vec N   (tuned policy; must match B1 or B2)
//   --n    N                  (positive float element count; 4B each)
//
// Output: "P3_TARGET OK" + exit 0 on success. Non-zero exit on any error.
// Note: timing NOT used — ncu replays the kernel itself.

#include <cub/device/device_reduce.cuh>

#include <cuda/memory_resource>
#include <cuda/std/execution>
#include <cuda/std/functional>
#include <cuda/std/memory>

#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

#include "implementations/cub/cub_policy_selector.cuh"

namespace p3 {

using size_t = std::size_t;

struct CudaMallocMr {
  using value_type = char;

  void* allocate(const ::cuda::stream_ref, size_t bytes, size_t) { return allocate_sync(bytes, 0); }
  void deallocate(const ::cuda::stream_ref, void* p, size_t, size_t) { deallocate_sync(p, 0, 0); }

  void* allocate_sync(size_t bytes, size_t) {
    void* ptr = nullptr;
    const auto e = cudaMalloc(&ptr, bytes);
    if (e != cudaSuccess) throw std::runtime_error(std::string("cudaMalloc: ") + cudaGetErrorString(e));
    return ptr;
  }

  void deallocate_sync(void* p, size_t, size_t) { if (p) cudaFree(p); }

  friend bool operator==(const CudaMallocMr&, const CudaMallocMr&) noexcept { return true; }
  friend bool operator!=(const CudaMallocMr&, const CudaMallocMr&) noexcept { return false; }
  static constexpr void get_property(const CudaMallocMr&, ::cuda::mr::device_accessible) noexcept {}
};

std::vector<float> random_input(size_t n) {
  std::mt19937                            rng(0x12345678u);
  std::uniform_real_distribution<float>   d(-1.0F, 1.0F);
  std::vector<float> v(n);
  constexpr float kScale = 0.00390625F;  // 2^-8, matches P2-5 spec
  for (size_t i = 0; i < n; ++i) v[i] = kScale * d(rng);
  return v;
}

// Common device setup used by both default and tuned paths.
struct DeviceBuffers {
  float*  d_in  = nullptr;
  float*  d_out = nullptr;

  explicit DeviceBuffers(size_t n) {
    if (cudaMalloc(reinterpret_cast<void**>(&d_in), n * sizeof(float)) != cudaSuccess)
      throw std::runtime_error(std::string("cudaMalloc d_in: ") + cudaGetErrorString(cudaGetLastError()));
    fill(n);
    if (cudaMalloc(reinterpret_cast<void**>(&d_out), sizeof(float)) != cudaSuccess) {
      cudaFree(d_in);
      throw std::runtime_error(std::string("cudaMalloc d_out: ") + cudaGetErrorString(cudaGetLastError()));
    }
  }

  void fill(size_t n) {
    std::vector<float> h = random_input(n);
    if (cudaMemcpy(d_in, h.data(), n * sizeof(float), cudaMemcpyHostToDevice) != cudaSuccess)
      throw std::runtime_error(std::string("H2D cudaMemcpy: ") + cudaGetErrorString(cudaGetLastError()));
  }

  ~DeviceBuffers() {
    if (d_in)  cudaFree(d_in);
    if (d_out) cudaFree(d_out);
  }

  DeviceBuffers(const DeviceBuffers&) = delete;
  DeviceBuffers& operator=(const DeviceBuffers&) = delete;
};

namespace detail {

template <typename SelT>
int launch_tuned(const DeviceBuffers& buf, size_t n) {
  CudaMallocMr alloc;
  const auto stream_prop =
      ::cuda::std::execution::prop{::cuda::mr::get_memory_resource, ::cuda::mr::resource_ref<>{alloc}};
  auto env = cuda::std::execution::env{
      ::cuda::stream_ref{::cudaStream_t{nullptr}},
      stream_prop,
      cuda::execution::tune(SelT{})};

  const cudaError_t e = cub::DeviceReduce::Reduce(buf.d_in, buf.d_out,
                                                  static_cast<int>(n),
                                                  cuda::std::plus<>{}, 0.0F, env);
  if (e != cudaSuccess) throw std::runtime_error(std::string("Reduce failed: ") + cudaGetErrorString(e));
  return 0;
}

}  // namespace detail

int launch_default(size_t n) {
  DeviceBuffers buf(n);
  CudaMallocMr alloc;
  const auto stream_prop =
      ::cuda::std::execution::prop{::cuda::mr::get_memory_resource, ::cuda::mr::resource_ref<>{alloc}};
  auto env = cuda::std::execution::env{
      ::cuda::stream_ref{::cudaStream_t{nullptr}},
      stream_prop};

  const cudaError_t e = cub::DeviceReduce::Reduce(buf.d_in, buf.d_out,
                                                  static_cast<int>(n),
                                                  cuda::std::plus<>{}, 0.0F, env);
  if (e != cudaSuccess) throw std::runtime_error(std::string("Reduce failed: ") + cudaGetErrorString(e));
  return 0;
}

template <typename SelT>
int launch_tuned(size_t n) {
  DeviceBuffers buf(n);
  return detail::launch_tuned<SelT>(buf, n);
}

}  // namespace p3

int main(int argc, char** argv) {
  bool        default_impl = false;
  int         tpb = 0, ipt = 0, vec = 0;
  std::size_t n   = 4096;

  for (int i = 1; i < argc; ++i) {
    const std::string s = argv[i];
    auto need = [&]() -> const char* {
      if (i + 1 >= argc) throw std::runtime_error("missing value for " + s);
      return argv[++i];
    };
    if      (s == "--impl") {
      const std::string v = need();
      if      (v == "default") default_impl = true;
      else if (v == "tuned")   {}
      else throw std::runtime_error("bad --impl: " + v);
    }
    else if (s == "--tpb") tpb = std::atoi(need());
    else if (s == "--ipt") ipt = std::atoi(need());
    else if (s == "--vec") vec = std::atoi(need());
    else if (s == "--n")   n   = static_cast<std::size_t>(std::strtoull(need(), nullptr, 10));
    else throw std::runtime_error("unknown arg: " + s);
  }

  if (default_impl && (tpb || ipt || vec))
    throw std::runtime_error("--impl default cannot mix with --tpb/--ipt/--vec");
  if (!default_impl && !(tpb && ipt && vec))
    throw std::runtime_error("specify --impl default  OR  --tpb N --ipt N --vec N");
  if (n == 0) throw std::runtime_error("--n must be > 0");

  try {
    int rc = 0;
    if (default_impl) {
      rc = p3::launch_default(n);
    } else if (tpb == 768 && ipt == 7 && vec == 2) {
      rc = p3::launch_tuned<reduce_harness::CubTunedPolicySelector<768, 7, 2>>(n);
    } else if (tpb == 768 && ipt == 8 && vec == 4) {
      rc = p3::launch_tuned<reduce_harness::CubTunedPolicySelector<768, 8, 4>>(n);
    } else {
      std::fprintf(stderr, "p3 target: --tpb/%d --ipt/%d --vec/%d not in supported set (B1=(768,7,2), B2=(768,8,4))\n",
                   tpb, ipt, vec);
      return 2;
    }
    if (rc == 0) std::printf("P3_TARGET OK\n");
    return rc;
  } catch (const std::exception& e) {
    std::fprintf(stderr, "p3 target: %s\n", e.what());
    return 2;
  }
}
