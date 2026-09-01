// P2-5 correctness re-verification with random input (decision_P2.md §5.3).
//
// Standalone (non-nvbench) executable. Correctness is not a measurement, so a
// single process runs all 20 cells.
//
// Gate (decision_P2.md §5.3 line 186):
//   rel_error = |observed - reference| / max(|reference|, 1.0)   <   5e-05
// for ALL 20 cells; otherwise EXIT_FAILURE.
//
// Input (decision_P2.md §5.3 line 184; configs/protocols/p2_tuning_v1.yaml):
//   std::mt19937 rng(0x12345678u);
//   std::uniform_real_distribution<float> dist(-1.f, 1.f);
//   values[i] = 0.00390625f * dist(rng);     // 0.00390625 = 2^-8
//
// The CUDA body uses the same env composition the frozen 50-variant bench uses
// (third_party/cccl/nvbench_helper/nvbench_helper.cuh:769):
//
//   cuda::std::execution::env{
//     ::cuda::stream_ref{ stream },
//     ::cuda::std::execution::prop{ cuda::mr::get_memory_resource,
//                                   ::cuda::mr::resource_ref<>{ alloc } },
//     cuda::execution::tune( CubTunedPolicySelector<TPB,IPT,VEC>{} )};
//
// Differences: stream = nullptr (default stream), and a local cudaMalloc/
// cudaFree MR in place of the nvbench-helper caching allocator whose
// do_allocate is a bare cudaMalloc — functionally identical here.
//
// Best-5 (from P2-4 200-cell sweep, geometric mean over the 4 N):
//   v30 (768,7,2)   v14 (256,16,2)   v15 (256,16,4)   v33 (768,12,4)   v32 (768,12,2)

#include <cub/device/device_reduce.cuh>

#include <cuda/memory_resource>
#include <cuda/std/execution>
#include <cuda/std/functional>
#include <cuda/std/memory>

#include "common/benchmark_common.cuh"
#include "implementations/cub/cub_policy_selector.cuh"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <map>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace p25 {

using size_t = std::size_t;

constexpr unsigned kSeedU32 = 0x12345678u;
constexpr double   kRtolHalf = 5.0e-5;   // rtol * 0.5 (decision §5.3)
constexpr size_t   kN[4] = {4096u, 65536u, 262144u, 268435456u};

struct Variant {
  const char* label;
  int         tpb;
  int         ipt;
  int         vec;
};
constexpr Variant kBest5[5] = {
    {"v30", 768, 7, 2},
    {"v14", 256, 16, 2},
    {"v15", 256, 16, 4},
    {"v33", 768, 12, 4},
    {"v32", 768, 12, 2},
};

// Minimal cudaMalloc/cudaFree memory resource with both the sync and async
// interfaces, mirroring the proven nvbench_helper.cuh::caching_allocator_t.
struct CudaMallocMr {
  using value_type = char;

  void* allocate(const ::cuda::stream_ref /*stream*/, size_t bytes, size_t /* alignment */) {
    return allocate_sync(bytes, 0);
  }

  void deallocate(const ::cuda::stream_ref /*stream*/, void* ptr, size_t bytes, size_t /* alignment */) {
    deallocate_sync(ptr, bytes, 0);
  }

  void* allocate_sync(size_t bytes, size_t /* alignment */) {
    void*    ptr = nullptr;
    const auto e = cudaMalloc(&ptr, bytes);
    if (e != cudaSuccess) throw std::runtime_error(std::string("cudaMalloc failed: ") + cudaGetErrorString(e));
    return ptr;
  }

  void deallocate_sync(void* ptr, size_t, size_t) {
    if (ptr != nullptr) cudaFree(ptr);
  }

  friend bool operator==(const CudaMallocMr&, const CudaMallocMr&) noexcept { return true; }
  friend bool operator!=(const CudaMallocMr&, const CudaMallocMr&) noexcept { return false; }

  static constexpr void get_property(const CudaMallocMr&, cuda::mr::device_accessible) noexcept {}
};

struct Cell {
  Variant variant;
  size_t  n;
  float   observed;
  double  reference;
  double  abs_error;
  double  rel_error;
  bool    gate_pass;     // rel_error < 5e-5
  bool    harness_pass;  // evaluate_correctness (atol=1e-3, rtol=1e-4)
};

std::vector<float> make_random_input(size_t n) {
  std::mt19937                            rng(kSeedU32);
  std::uniform_real_distribution<float>   dist(-1.0F, 1.0F);
  std::vector<float>                      values(n);
  constexpr float                         kScale = 0.00390625F;   // 2^-8
  for (size_t i = 0; i < n; ++i) values[i] = kScale * dist(rng);
  return values;
}

double host_reference(const std::vector<float>& v) {
  double s = 0.0;
  for (float x : v) s += static_cast<double>(x);
  return s;
}

template <typename SelT>
Cell run_one_cell(const Variant& v, size_t n, const std::vector<float>& input) {
  Cell c;
  c.variant   = v;
  c.n         = n;
  c.reference = host_reference(input);

  float* d_in = nullptr;
  float* d_out = nullptr;
  const cudaError_t e1 = cudaMalloc(reinterpret_cast<void**>(&d_in), n * sizeof(float));
  if (e1 != cudaSuccess) throw std::runtime_error(std::string("cudaMalloc d_in failed: ") + cudaGetErrorString(e1));
  const cudaError_t e2 = cudaMalloc(reinterpret_cast<void**>(&d_out), sizeof(float));
  if (e2 != cudaSuccess) {
    cudaFree(d_in);
    throw std::runtime_error(std::string("cudaMalloc d_out failed: ") + cudaGetErrorString(e2));
  }
  const cudaError_t e3 = cudaMemcpy(d_in, input.data(), n * sizeof(float), cudaMemcpyHostToDevice);
  if (e3 != cudaSuccess) {
    cudaFree(d_in);
    cudaFree(d_out);
    throw std::runtime_error(std::string("cudaMemcpy H->D failed: ") + cudaGetErrorString(e3));
  }

  CudaMallocMr alloc;
  const auto   env = cuda::std::execution::env{
    ::cuda::stream_ref{::cudaStream_t{nullptr}},
    ::cuda::std::execution::prop{cuda::mr::get_memory_resource, ::cuda::mr::resource_ref<>{alloc}},
    cuda::execution::tune(SelT{ })};

  const cudaError_t err = cub::DeviceReduce::Reduce(d_in, d_out, static_cast<int>(n),
                                                     cuda::std::plus<>{}, float{0.0F}, env);

  float observed = 0.0F;
  const cudaError_t e4 = cudaMemcpy(&observed, d_out, sizeof(float), cudaMemcpyDeviceToHost);
  const cudaError_t e5 = cudaStreamSynchronize(nullptr);
  cudaFree(d_in);
  cudaFree(d_out);

  if (err == cudaSuccess && e4 == cudaSuccess && e5 == cudaSuccess) {
    c.observed    = observed;
    c.abs_error   = std::abs(static_cast<double>(observed) - c.reference);
    c.rel_error   = c.abs_error / std::max<std::double_t>(std::abs(c.reference), 1.0);
    c.gate_pass   = c.rel_error < kRtolHalf;
    const auto    h = ::reduce_harness::evaluate_correctness(n, observed, static_cast<float>(c.reference));
    c.harness_pass = h.pass;
    return c;
  }
  const char* msgs[3] = {
    (err == cudaSuccess ? nullptr : cudaGetErrorString(err)),
    (e4 == cudaSuccess ? nullptr : cudaGetErrorString(e4)),
    (e5 == cudaSuccess ? nullptr : cudaGetErrorString(e5)),
  };
  std::string what;
  for (const char* m : msgs) {
    if (m != nullptr) {
      if (!what.empty()) what += " ; ";
      what += m;
    }
  }
  throw std::runtime_error("P2-5 cell " + std::string(v.label) + " N=" + std::to_string(n) + " failed: " + what);
}

inline void append_str(std::string& os, const char* s) {
  for (; *s != '\0'; ++s) {
    switch (*s) {
      case '"': os += "\\\""; break;
      case '\\': os += "\\\\"; break;
      case '\n': os += "\\n"; break;
      case '\r': os += "\\r"; break;
      case '\t': os += "\\t"; break;
      default:
        if (static_cast<unsigned char>(*s) < 0x20u) {
          char buf[8];
          std::snprintf(buf, sizeof(buf), "\\u%04x", static_cast<unsigned>(*s));
          os += buf;
        } else {
          os += *s;
        }
        break;
    }
  }
}

inline void append_num(std::string& os, double v) {
  std::ostringstream tmp;
  tmp << std::fixed << std::setprecision(10) << v;
  os += tmp.str();
}

inline void append_num(std::string& os, int v) { os += std::to_string(v); }
inline void append_num(std::string& os, long v) { os += std::to_string(v); }
inline void append_num(std::string& os, size_t v) { os += std::to_string(v); }

std::string summary_json(const std::vector<Cell>& cells, const std::string& cell_dir) {
  bool all_pass = true;
  for (const auto& c : cells) all_pass = all_pass && c.gate_pass;

  std::string os;
  os.reserve(16384);
  os += "{\n";
  os += "  \"semantic\": \"P2-5_correctness_random_input\",\n";
  os += "  \"protocol_source\": \"configs/protocols/p2_tuning_v1.yaml\",\n";
  os += "  \"seed\": \"0x12345678\",\n";
  os += "  \"input_formula\": \"0.00390625 * uniform_real<float>(-1,1) \",\n";
  os += "  \"variant_source\": \"P2-4 200-cell best-5 (geometric mean over N, per-cell 4/4)\",\n";
  os += "  \"gate\": {\"metric\": \"rel_error\", \"op\": \"<\", \"threshold\": 5.0e-05, \"scope\": \"all 20 cells\"},\n";
  os += "  \"reference_gate\": {\"atol\": 1.0e-3, \"rtol\": 1.0e-4, \"source\": \"evaluate_correctness\"},\n";
  os += "  \"cuda_api\": \"cub::DeviceReduce::Reduce(d_in, d_out, n, plus<>{}, 0.0F, env)\",\n";
  os += "  \"env\": {\"stream\": \"nullptr (default)\", \"mr\": \"CudaMallocMr (cudaMalloc/cudaFree)\",\n";
  os += "           \"tune\": \"selector<tpb, ipt, vec> per variant\"},\n";
  os += "  \"variants\": [";
  for (size_t i = 0; i < 5; ++i) {
    if (i) os += ", ";
    os += "{\"id\": \"";
    append_str(os, kBest5[i].label);
    os += "\", \"tpb\": ";
    append_num(os, kBest5[i].tpb);
    os += ", \"ipt\": ";
    append_num(os, kBest5[i].ipt);
    os += ", \"vec\": ";
    append_num(os, kBest5[i].vec);
    os += "}";
  }
  os += "],\n";
  os += "  \"n_values\": [";
  for (size_t i = 0; i < 4; ++i) {
    if (i) os += ", ";
    append_num(os, kN[i]);
  }
  os += "],\n";
  os += "  \"cases\": [\n";
  for (size_t i = 0; i < cells.size(); ++i) {
    const Cell& c = cells[i];
    os += "    {\"variant\": \"";
    append_str(os, c.variant.label);
    os += "\", \"tpb\": ";
    append_num(os, c.variant.tpb);
    os += ", \"ipt\": ";
    append_num(os, c.variant.ipt);
    os += ", \"vec\": ";
    append_num(os, c.variant.vec);
    os += ", \"N\": ";
    append_num(os, c.n);
    os += ", \"observed\": ";
    append_num(os, c.observed);
    os += ", \"reference\": ";
    append_num(os, c.reference);
    os += ", \"abs_error\": ";
    append_num(os, c.abs_error);
    os += ", \"rel_error\": ";
    append_num(os, c.rel_error);
    os += ", \"gate_pass\": ";
    os += c.gate_pass ? "true" : "false";
    os += ", \"harness_pass\": ";
    os += c.harness_pass ? "true" : "false";
    if (!cell_dir.empty()) {
      os += ", \"cell_file\": \"";
      append_str(os, cell_dir.c_str());
      os += "/variant_";
      append_str(os, c.variant.label);
      os += "_N";
      append_num(os, c.n);
      os += "_correctness.json\"";
    }
    os += "}";
    if (i + 1 < cells.size()) os += ",";
    os += "\n";
  }
  os += "  ],\n";
  os += "  \"status\": \"";
  os += all_pass ? "PASS" : "FAIL";
  os += "\"\n";
  os += "}\n";
  return os;
}

void write_cell_file(const std::string& dir, const Cell& c) {
  std::string path = dir;
  path += "/variant_";
  path += c.variant.label;
  path += "_N";
  path += std::to_string(c.n);
  path += "_correctness.json";
  std::ofstream of(path);
  std::string   os;
  os += "{\n";
  os += "  \"variant\": \"";
  append_str(os, c.variant.label);
  os += "\",\n";
  os += "  \"tpb\": ";
  append_num(os, c.variant.tpb);
  os += ",\n";
  os += "  \"ipt\": ";
  append_num(os, c.variant.ipt);
  os += ",\n";
  os += "  \"vec\": ";
  append_num(os, c.variant.vec);
  os += ",\n";
  os += "  \"N\": ";
  append_num(os, c.n);
  os += ",\n";
  os += "  \"observed\": ";
  append_num(os, c.observed);
  os += ",\n";
  os += "  \"reference\": ";
  append_num(os, c.reference);
  os += ",\n";
  os += "  \"abs_error\": ";
  append_num(os, c.abs_error);
  os += ",\n";
  os += "  \"rel_error\": ";
  append_num(os, c.rel_error);
  os += ",\n";
  os += "  \"gate\": {\"metric\": \"rel_error\", \"threshold\": 5.0e-05, \"pass\": ";
  os += c.gate_pass ? "true" : "false";
  os += "},\n";
  os += "  \"harness_pass\" : ";
  os += c.harness_pass ? "true" : "false";
  os += "\n";
  os += "}\n";
  of << os;
}

}  // namespace p25

int main(int argc, char** argv) {
  std::string cell_dir;
  std::string out_path;
  for (int i = 1; i < argc; ++i) {
    std::string s = argv[i];
    if (s == "--write-cells" && i + 1 < argc) cell_dir = argv[++i];
    else if (s == "--output" && i + 1 < argc) out_path = argv[++i];
    else {
      std::fprintf(stderr, "p25_correctness: unknown arg %s\n", s.c_str());
      return 2;
    }
  }

  try {
    const int dev = 0;
    if (const cudaError_t e = cudaSetDevice(dev); e != cudaSuccess) {
      throw std::runtime_error(std::string("cudaSetDevice failed: ") + cudaGetErrorString(e));
    }
    cudaDeviceProp prop{};
    if (const cudaError_t e = cudaGetDeviceProperties(&prop, dev); e != cudaSuccess) {
      throw std::runtime_error(std::string("cudaGetDeviceProperties failed: ") + cudaGetErrorString(e));
    }

    std::printf("P2-5 correctness re-verification (random input, 5 variants x 4 N = 20 cells)\n");
    std::printf("GPU: %s (sm_%d%d)\n", prop.name, prop.major, prop.minor);
    std::printf("Gate: rel_error < 5.0e-05 (decision_P2.md §5.3)\n");
    std::printf("Seed: 0x12345678 (std::mt19937)\n");

    std::vector<p25::Cell> cells;
    cells.reserve(20);

    auto run_variant = [&](auto selector, const p25::Variant& v) {
      using SelT = decltype(selector);
      for (size_t i = 0; i < 4; ++i) {
        const size_t n = p25::kN[i];
        p25::Cell    c = p25::run_one_cell<SelT>(v, n, p25::make_random_input(n));
        if (!cell_dir.empty()) p25::write_cell_file(cell_dir, c);
        cells.push_back(c);
        std::printf("  [%2zu/20] %s (%d,%d,%d) N=%-10zu obs=%.6f rel=%.3e %s\n",
                    cells.size(), v.label, v.tpb, v.ipt, v.vec, c.n,
                    c.observed, c.rel_error, c.gate_pass ? "PASS" : "FAIL");
      }
    };

    run_variant(::reduce_harness::CubTunedPolicySelector<768, 7, 2>{}, p25::kBest5[0]);
    run_variant(::reduce_harness::CubTunedPolicySelector<256, 16, 2>{}, p25::kBest5[1]);
    run_variant(::reduce_harness::CubTunedPolicySelector<256, 16, 4>{}, p25::kBest5[2]);
    run_variant(::reduce_harness::CubTunedPolicySelector<768, 12, 4>{}, p25::kBest5[3]);
    run_variant(::reduce_harness::CubTunedPolicySelector<768, 12, 2>{}, p25::kBest5[4]);

    const std::string json = p25::summary_json(cells, cell_dir);
    if (!out_path.empty()) {
      std::ofstream of(out_path);
      of << json;
    }
    std::printf("\n%s", json.c_str());

    bool all_pass = true;
    for (const auto& c : cells) all_pass = all_pass && c.gate_pass;
    std::printf("\nP2-5 VERDICT: %s\n", all_pass ? "PASS" : "FAIL");
    return all_pass ? 0 : 1;
  } catch (const std::exception& err) {
    std::fprintf(stderr, "p25_correctness: %s\n", err.what());
    return 3;
  }
}
