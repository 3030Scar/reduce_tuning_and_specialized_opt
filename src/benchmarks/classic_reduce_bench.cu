// Classic CUDA reduction history benchmark for F_final_validation/index1.
// Each invocation measures one fixed teaching implementation across all requested
// independent rounds.  It deliberately has no CUB dependency or tuning path.
#include "common/cuda_check.cuh"

#include <cuda_runtime.h>

#if defined(CLASSIC_REDUCE_NVBENCH)
#include <nvbench/nvbench.cuh>
#include <thrust/device_vector.h>
#include <thrust/iterator/counting_iterator.h>
#include <thrust/transform.h>
#endif

#include <algorithm>
#include <chrono>
#include <cmath>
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
constexpr int kThreads = 256;
constexpr int kIpt = 8;

std::size_t positive_size(const char* text, const char* name) {
  try {
    const auto value = std::stoull(text);
    if (value == 0 || value > std::numeric_limits<std::size_t>::max()) throw std::out_of_range("range");
    return static_cast<std::size_t>(value);
  } catch (...) { throw std::invalid_argument(std::string(name) + " must be a positive integer"); }
}

int positive_int(const char* text, const char* name) {
  const auto value = positive_size(text, name);
  if (value > static_cast<std::size_t>(std::numeric_limits<int>::max())) throw std::invalid_argument(std::string(name) + " is too large");
  return static_cast<int>(value);
}

__global__ void g0_global_tree(const float* input, float* output, std::size_t n) {
  const std::size_t index = static_cast<std::size_t>(blockIdx.x) * blockDim.x + threadIdx.x;
  const std::size_t base = index * 2;
  if (base < n) output[index] = input[base] + (base + 1 < n ? input[base + 1] : 0.0f);
}

__global__ void g1_interleaved_modulo(const float* input, float* output, std::size_t n) {
  __shared__ float data[kThreads];
  const unsigned tid = threadIdx.x;
  const std::size_t index = static_cast<std::size_t>(blockIdx.x) * blockDim.x + tid;
  data[tid] = index < n ? input[index] : 0.0f;
  __syncthreads();
  for (unsigned stride = 1; stride < kThreads; stride <<= 1) {
    if ((tid % (stride * 2)) == 0 && tid + stride < kThreads) data[tid] += data[tid + stride];
    __syncthreads();
  }
  if (tid == 0) output[blockIdx.x] = data[0];
}

__global__ void g2_interleaved_index(const float* input, float* output, std::size_t n) {
  __shared__ float data[kThreads];
  const unsigned tid = threadIdx.x;
  const std::size_t index = static_cast<std::size_t>(blockIdx.x) * blockDim.x + tid;
  data[tid] = index < n ? input[index] : 0.0f;
  __syncthreads();
  for (unsigned stride = 1; stride < kThreads; stride <<= 1) {
    const unsigned reduced = 2 * stride * tid;
    if (reduced < kThreads) data[reduced] += data[reduced + stride];
    __syncthreads();
  }
  if (tid == 0) output[blockIdx.x] = data[0];
}

__global__ void g3_sequential(const float* input, float* output, std::size_t n) {
  __shared__ float data[kThreads];
  const unsigned tid = threadIdx.x;
  const std::size_t index = static_cast<std::size_t>(blockIdx.x) * blockDim.x + tid;
  data[tid] = index < n ? input[index] : 0.0f;
  __syncthreads();
  for (unsigned stride = kThreads / 2; stride > 0; stride >>= 1) {
    if (tid < stride) data[tid] += data[tid + stride];
    __syncthreads();
  }
  if (tid == 0) output[blockIdx.x] = data[0];
}

__global__ void g4_first_add(const float* input, float* output, std::size_t n) {
  __shared__ float data[kThreads];
  const unsigned tid = threadIdx.x;
  const std::size_t base = static_cast<std::size_t>(blockIdx.x) * (2 * blockDim.x) + tid;
  data[tid] = (base < n ? input[base] : 0.0f) + (base + blockDim.x < n ? input[base + blockDim.x] : 0.0f);
  __syncthreads();
  for (unsigned stride = kThreads / 2; stride > 0; stride >>= 1) {
    if (tid < stride) data[tid] += data[tid + stride];
    __syncthreads();
  }
  if (tid == 0) output[blockIdx.x] = data[0];
}

__device__ __forceinline__ void reduce_last_warp(volatile float* data, unsigned tid) {
  data[tid] += data[tid + 32]; data[tid] += data[tid + 16]; data[tid] += data[tid + 8];
  data[tid] += data[tid + 4]; data[tid] += data[tid + 2]; data[tid] += data[tid + 1];
}

__global__ void g5_unroll_warp(const float* input, float* output, std::size_t n) {
  __shared__ float data[kThreads];
  const unsigned tid = threadIdx.x;
  const std::size_t base = static_cast<std::size_t>(blockIdx.x) * (2 * blockDim.x) + tid;
  data[tid] = (base < n ? input[base] : 0.0f) + (base + blockDim.x < n ? input[base + blockDim.x] : 0.0f);
  __syncthreads();
  for (unsigned stride = kThreads / 2; stride > 32; stride >>= 1) {
    if (tid < stride) data[tid] += data[tid + stride];
    __syncthreads();
  }
  if (tid < 32) reduce_last_warp(data, tid);
  if (tid == 0) output[blockIdx.x] = data[0];
}

template <unsigned BlockSize>
__global__ void g6_complete_unroll(const float* input, float* output, std::size_t n) {
  __shared__ float data[BlockSize];
  const unsigned tid = threadIdx.x;
  const std::size_t base = static_cast<std::size_t>(blockIdx.x) * (2 * BlockSize) + tid;
  data[tid] = (base < n ? input[base] : 0.0f) + (base + BlockSize < n ? input[base + BlockSize] : 0.0f);
  __syncthreads();
  if constexpr (BlockSize >= 512) { if (tid < 256) data[tid] += data[tid + 256]; __syncthreads(); }
  if constexpr (BlockSize >= 256) { if (tid < 128) data[tid] += data[tid + 128]; __syncthreads(); }
  if constexpr (BlockSize >= 128) { if (tid < 64) data[tid] += data[tid + 64]; __syncthreads(); }
  if (tid < 32) reduce_last_warp(data, tid);
  if (tid == 0) output[blockIdx.x] = data[0];
}

__device__ __forceinline__ float warp_sum(float value) {
  for (int delta = 16; delta > 0; delta >>= 1) value += __shfl_down_sync(0xffffffff, value, delta);
  return value;
}

__global__ void g7_multiple_items(const float* input, float* output, std::size_t n) {
  __shared__ float warps[kThreads / 32];
  const unsigned tid = threadIdx.x;
  const std::size_t base = (static_cast<std::size_t>(blockIdx.x) * kThreads + tid) * kIpt;
  float sum = 0.0f;
  #pragma unroll
  for (int item = 0; item < kIpt; ++item) if (base + item < n) sum += input[base + item];
  sum = warp_sum(sum);
  if ((tid & 31) == 0) warps[tid / 32] = sum;
  __syncthreads();
  sum = tid < kThreads / 32 ? warps[tid] : 0.0f;
  if (tid < 32) sum = warp_sum(sum);
  if (tid == 0) output[blockIdx.x] = sum;
}

__global__ void g8_shuffle(const float* input, float* output, std::size_t n) {
  // Same fixed IPT as G7, but all block-level reductions use warp shuffles.
  __shared__ float warps[kThreads / 32];
  const unsigned tid = threadIdx.x;
  const std::size_t base = (static_cast<std::size_t>(blockIdx.x) * kThreads + tid) * kIpt;
  float sum = 0.0f;
  #pragma unroll
  for (int item = 0; item < kIpt; ++item) if (base + item < n) sum += input[base + item];
  sum = warp_sum(sum);
  if ((tid & 31) == 0) warps[tid / 32] = sum;
  __syncthreads();
  sum = tid < kThreads / 32 ? warps[tid] : 0.0f;
  if (tid < 32) sum = warp_sum(sum);
  if (tid == 0) output[blockIdx.x] = sum;
}

__global__ void g9_vector_shuffle(const float* input, float* output, std::size_t n) {
  __shared__ float warps[kThreads / 32];
  const unsigned tid = threadIdx.x;
  const std::size_t base = (static_cast<std::size_t>(blockIdx.x) * kThreads + tid) * kIpt * 4;
  float sum = 0.0f;
  if ((reinterpret_cast<std::uintptr_t>(input) & (alignof(float4) - 1)) == 0) {
    const float4* vectors = reinterpret_cast<const float4*>(input);
    #pragma unroll
    for (int item = 0; item < kIpt; ++item) {
      const std::size_t offset = base + static_cast<std::size_t>(item) * 4;
      if (offset + 3 < n) { const float4 v = vectors[offset / 4]; sum += v.x + v.y + v.z + v.w; }
      else for (std::size_t tail = offset; tail < n && tail < offset + 4; ++tail) sum += input[tail];
    }
  } else {
    for (int item = 0; item < kIpt * 4; ++item) if (base + item < n) sum += input[base + item];
  }
  sum = warp_sum(sum);
  if ((tid & 31) == 0) warps[tid / 32] = sum;
  __syncthreads();
  sum = tid < kThreads / 32 ? warps[tid] : 0.0f;
  if (tid < 32) sum = warp_sum(sum);
  if (tid == 0) output[blockIdx.x] = sum;
}

enum class Implementation { G0, G1, G2, G3, G4, G5, G6, G7, G8, G9 };

Implementation parse_implementation(const std::string& value) {
  if (value == "G0") return Implementation::G0; if (value == "G1") return Implementation::G1;
  if (value == "G2") return Implementation::G2; if (value == "G3") return Implementation::G3;
  if (value == "G4") return Implementation::G4; if (value == "G5") return Implementation::G5;
  if (value == "G6") return Implementation::G6; if (value == "G7") return Implementation::G7;
  if (value == "G8") return Implementation::G8; if (value == "G9") return Implementation::G9;
  throw std::invalid_argument("implementation must be G0 through G9");
}

std::size_t output_count(Implementation implementation, std::size_t n) {
  const std::size_t consumed = implementation == Implementation::G0 ? 2 :
      (implementation == Implementation::G1 || implementation == Implementation::G2 || implementation == Implementation::G3 ? kThreads :
       (implementation == Implementation::G4 || implementation == Implementation::G5 || implementation == Implementation::G6 ? 2 * kThreads :
        (implementation == Implementation::G9 ? 4 * kThreads * kIpt : kThreads * kIpt)));
  return (n + consumed - 1) / consumed;
}

void launch_stage(Implementation implementation, const float* input, float* output, std::size_t n) {
  const auto outputs = output_count(implementation, n);
  const auto blocks = static_cast<unsigned>(implementation == Implementation::G0 ? (outputs + kThreads - 1) / kThreads : outputs);
  switch (implementation) {
    case Implementation::G0: g0_global_tree<<<blocks, kThreads>>>(input, output, n); break;
    case Implementation::G1: g1_interleaved_modulo<<<blocks, kThreads>>>(input, output, n); break;
    case Implementation::G2: g2_interleaved_index<<<blocks, kThreads>>>(input, output, n); break;
    case Implementation::G3: g3_sequential<<<blocks, kThreads>>>(input, output, n); break;
    case Implementation::G4: g4_first_add<<<blocks, kThreads>>>(input, output, n); break;
    case Implementation::G5: g5_unroll_warp<<<blocks, kThreads>>>(input, output, n); break;
    case Implementation::G6: g6_complete_unroll<kThreads><<<blocks, kThreads>>>(input, output, n); break;
    case Implementation::G7: g7_multiple_items<<<blocks, kThreads>>>(input, output, n); break;
    case Implementation::G8: g8_shuffle<<<blocks, kThreads>>>(input, output, n); break;
    case Implementation::G9: g9_vector_shuffle<<<blocks, kThreads>>>(input, output, n); break;
  }
  REDUCE_CUDA_CHECK(cudaGetLastError());
}

const float* reduce(Implementation implementation, const float* input, float* buffer_a, float* buffer_b, std::size_t n) {
  const float* source = input;
  float* destination = buffer_a;
  while (n > 1) {
    const auto next = output_count(implementation, n);
    launch_stage(implementation, source, destination, n);
    n = next;
    source = destination;
    destination = destination == buffer_a ? buffer_b : buffer_a;
  }
  return source;
}

struct InputValue {
  __host__ __device__ float operator()(std::size_t index) const {
    return 0.5f + static_cast<float>(index % 13) * 0.03125f;
  }
};

float input_value(std::size_t index) { return InputValue{}(index); }

void print_number_array(const std::vector<float>& values) {
  for (std::size_t i = 0; i < values.size(); ++i) { if (i) std::cout << ", "; std::cout << values[i]; }
}

int run_cpu(std::size_t n, int rounds, int samples) {
  std::vector<float> host(n);
  // Preserve the pre-existing C0 serial reference identity: it accumulates
  // serially in host double precision and returns an FP32 scalar.  A naive
  // FP32 serial accumulator loses increments at large N and is not correct
  // under the project's FP32 output tolerance.
  double expected = 0.0;
  for (std::size_t i = 0; i < n; ++i) { host[i] = input_value(i); expected += host[i]; }
  // 64 MiB exceeds the observable LLC on the target laptop.  It is touched
  // before each timed sample and is intentionally excluded from the timer.
  std::vector<unsigned char> eviction(64ULL << 20, 1);
  volatile unsigned long long eviction_sink = 0;
  auto touch_cache = [&]() {
    for (std::size_t i = 0; i < eviction.size(); i += 64) eviction_sink += eviction[i];
  };
  auto serial_reduce = [&]() {
    double sum = 0.0;
    for (float value : host) sum += value;
    return sum;
  };
  // This calibration is independent of candidate ranking.  It only prevents
  // host timer quantization from dominating tiny-N samples.
  const auto calibration_begin = std::chrono::steady_clock::now();
  volatile double calibration_value = serial_reduce();
  const auto calibration_end = std::chrono::steady_clock::now();
  const double one_call_s = std::chrono::duration<double>(calibration_end - calibration_begin).count();
  const int batch = n <= 1024 ? std::min(100000, std::max(1, static_cast<int>(std::ceil(0.001 / std::max(one_call_s, 1.0e-9))))) : 1;
  std::vector<std::vector<float>> all_samples;
  all_samples.reserve(rounds);
  float actual = 0.0f;
  for (int round = 0; round < rounds; ++round) {
    std::vector<float> elapsed; elapsed.reserve(samples);
    for (int sample = 0; sample < samples; ++sample) {
      touch_cache();
      const auto begin = std::chrono::steady_clock::now();
      double sum = 0.0;
      for (int call = 0; call < batch; ++call) sum = serial_reduce();
      const auto end = std::chrono::steady_clock::now();
      actual = static_cast<float>(sum);
      const float ms = static_cast<float>(std::chrono::duration<double, std::milli>(end - begin).count() / batch);
      if (std::abs(sum - expected) > 1e-4 + 1e-5 * std::abs(expected)) throw std::runtime_error("CPU correctness failed");
      elapsed.push_back(ms);
    }
    all_samples.push_back(std::move(elapsed));
  }
  std::cout << std::setprecision(12) << "{\n  \"implementation\": \"C0\",\n  \"N\": " << n
            << ",\n  \"correct\": true,\n  \"host_resident\": true,\n  \"accumulator\": \"FP64 existing C0 serial reference; output FP32\",\n  \"cache_policy\": \"best_effort_64MiB_eviction_outside_timer\",\n  \"cache_eviction_bytes\": " << eviction.size()
            << ",\n  \"timer_batch\": " << batch << ",\n  \"timer_batch_note\": \"amortized_per_call_compute_latency\",\n  \"last_actual_fp32\": " << actual
            << ",\n  \"rounds_samples_ms\": [";
  for (std::size_t r = 0; r < all_samples.size(); ++r) { if (r) std::cout << ", "; std::cout << "["; print_number_array(all_samples[r]); std::cout << "]"; }
  std::cout << "]\n}\n"; (void)calibration_value; (void)eviction_sink; return EXIT_SUCCESS;
}
}  // namespace

#if defined(CLASSIC_REDUCE_NVBENCH)
namespace {
template <Implementation Impl>
void classic_nvbench_reduce(nvbench::state& state) {
  const auto n = static_cast<std::size_t>(state.get_int64("N"));
  thrust::device_vector<float> input(n);
  const std::size_t workspace = std::max<std::size_t>(1, output_count(Implementation::G0, n));
  thrust::device_vector<float> buffer_a(workspace), buffer_b(workspace);
  thrust::transform(thrust::make_counting_iterator<std::size_t>(0),
                    thrust::make_counting_iterator<std::size_t>(n), input.begin(), InputValue{});
  state.add_element_count(static_cast<std::int64_t>(n));
  state.add_global_memory_reads<float>(static_cast<std::int64_t>(n));
  state.add_global_memory_writes<float>(1);
  state.exec(nvbench::exec_tag::gpu | nvbench::exec_tag::no_batch, [&](nvbench::launch&) {
    reduce(Impl, thrust::raw_pointer_cast(input.data()), thrust::raw_pointer_cast(buffer_a.data()),
           thrust::raw_pointer_cast(buffer_b.data()), n);
  });
  const float* final_value = reduce(Impl, thrust::raw_pointer_cast(input.data()), thrust::raw_pointer_cast(buffer_a.data()),
                                    thrust::raw_pointer_cast(buffer_b.data()), n);
  float observed = 0.0f;
  REDUCE_CUDA_CHECK(cudaMemcpy(&observed, final_value, sizeof(float), cudaMemcpyDeviceToHost));
  float expected = 0.0f;
  for (std::size_t i = 0; i < n; ++i) expected += InputValue{}(i);
  if (std::abs(static_cast<double>(observed) - expected) > 1.0e-4 + 1.0e-5 * std::abs(static_cast<double>(expected))) {
    throw std::runtime_error("classic NVBench FP32 SUM correctness failed");
  }
}
}  // namespace

#define CLASSIC_NVBENCH_ENTRY(index) \
  void classic_g##index##_fp32_sum(nvbench::state& state) { classic_nvbench_reduce<Implementation::G##index>(state); } \
  NVBENCH_BENCH(classic_g##index##_fp32_sum).set_name("classic_g" #index "_fp32_sum").add_int64_axis("N", {256, 1024, 4096, 16384, 65536, 262144, 1048576, 4194304, 16777216, 67108864, 268435456});
CLASSIC_NVBENCH_ENTRY(0)
CLASSIC_NVBENCH_ENTRY(1)
CLASSIC_NVBENCH_ENTRY(2)
CLASSIC_NVBENCH_ENTRY(3)
CLASSIC_NVBENCH_ENTRY(4)
CLASSIC_NVBENCH_ENTRY(5)
CLASSIC_NVBENCH_ENTRY(6)
CLASSIC_NVBENCH_ENTRY(7)
CLASSIC_NVBENCH_ENTRY(8)
CLASSIC_NVBENCH_ENTRY(9)
#undef CLASSIC_NVBENCH_ENTRY

#else
int main(int argc, char** argv) {
  try {
    if (argc != 5) throw std::invalid_argument("usage: classic_reduce_bench <G0..G9|C0> <N> <rounds> <samples>");
    const std::string name = argv[1]; const std::size_t n = positive_size(argv[2], "N");
    const int rounds = positive_int(argv[3], "rounds"); const int samples = positive_int(argv[4], "samples");
    if (name == "C0") return run_cpu(n, rounds, samples);
    const auto implementation = parse_implementation(name);
    std::vector<float> host(n); double expected = 0.0;
    for (std::size_t i = 0; i < n; ++i) { host[i] = input_value(i); expected += host[i]; }
    float *input = nullptr, *buffer_a = nullptr, *buffer_b = nullptr;
    const std::size_t workspace = std::max<std::size_t>(1, output_count(Implementation::G0, n));
    REDUCE_CUDA_CHECK(cudaMalloc(&input, n * sizeof(float))); REDUCE_CUDA_CHECK(cudaMalloc(&buffer_a, workspace * sizeof(float))); REDUCE_CUDA_CHECK(cudaMalloc(&buffer_b, workspace * sizeof(float)));
    REDUCE_CUDA_CHECK(cudaMemcpy(input, host.data(), n * sizeof(float), cudaMemcpyHostToDevice));
    cudaEvent_t start{}, stop{}; REDUCE_CUDA_CHECK(cudaEventCreate(&start)); REDUCE_CUDA_CHECK(cudaEventCreate(&stop));
    std::vector<std::vector<float>> all_samples; bool correct = true; float actual = 0.0f;
    for (int round = 0; round < rounds; ++round) {
      std::vector<float> one_round; one_round.reserve(samples);
      for (int sample = 0; sample < samples; ++sample) {
        REDUCE_CUDA_CHECK(cudaEventRecord(start)); reduce(implementation, input, buffer_a, buffer_b, n); REDUCE_CUDA_CHECK(cudaEventRecord(stop));
        REDUCE_CUDA_CHECK(cudaEventSynchronize(stop)); float ms{}; REDUCE_CUDA_CHECK(cudaEventElapsedTime(&ms, start, stop)); one_round.push_back(ms);
      }
      const float* final_value = reduce(implementation, input, buffer_a, buffer_b, n);
      REDUCE_CUDA_CHECK(cudaDeviceSynchronize());
      REDUCE_CUDA_CHECK(cudaMemcpy(&actual, final_value, sizeof(float), cudaMemcpyDeviceToHost));
      correct = correct && std::abs(static_cast<double>(actual) - expected) <= 1e-4 + 1e-5 * std::abs(expected);
      all_samples.push_back(std::move(one_round));
    }
    std::cout << std::setprecision(12) << "{\n  \"implementation\": \"" << name << "\",\n  \"N\": " << n
              << ",\n  \"rounds\": " << rounds << ",\n  \"samples_per_round\": " << samples << ",\n  \"correct\": " << (correct ? "true" : "false")
              << ",\n  \"expected_double\": " << expected << ",\n  \"last_actual_fp32\": " << actual << ",\n  \"effective_path\": \""
              << (implementation == Implementation::G9 ? "aligned_float4_vector_path" : "scalar_fp32") << "\",\n  \"rounds_samples_ms\": [";
    for (std::size_t r = 0; r < all_samples.size(); ++r) { if (r) std::cout << ", "; std::cout << "["; print_number_array(all_samples[r]); std::cout << "]"; }
    std::cout << "]\n}\n";
    REDUCE_CUDA_CHECK(cudaEventDestroy(stop)); REDUCE_CUDA_CHECK(cudaEventDestroy(start)); REDUCE_CUDA_CHECK(cudaFree(buffer_b)); REDUCE_CUDA_CHECK(cudaFree(buffer_a)); REDUCE_CUDA_CHECK(cudaFree(input));
    return correct ? EXIT_SUCCESS : EXIT_FAILURE;
  } catch (const std::exception& error) { std::cerr << "classic_reduce_bench: " << error.what() << '\n'; return EXIT_FAILURE; }
}
#endif
