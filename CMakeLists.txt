cmake_minimum_required(VERSION 3.25)

project(gpu_reduce_optimization VERSION 0.1.0 LANGUAGES CXX CUDA)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CUDA_STANDARD 17)
set(CMAKE_CUDA_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(NOT CMAKE_CUDA_ARCHITECTURES)
  set(CMAKE_CUDA_ARCHITECTURES 89 CACHE STRING "CUDA architectures" FORCE)
endif()

set(CCCL_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/third_party/cccl")
set(CCCL_SOURCE_DIR "${CCCL_ROOT}")
set(CCCL_BINARY_DIR "${CMAKE_CURRENT_BINARY_DIR}/cccl")

find_package(CUDAToolkit REQUIRED)
find_package(
  CCCL REQUIRED CONFIG
  COMPONENTS CUB libcudacxx
  NO_DEFAULT_PATH
  PATHS "${CCCL_ROOT}/lib/cmake/cccl"
)

# Invoke the dependency entrypoint from the pinned CCCL checkout so the
# project and the official benchmark use the same declared NVBench identity.
include("${CCCL_ROOT}/cmake/CCCLGetDependencies.cmake")
cccl_get_nvbench()

add_library(reduce_common INTERFACE)
target_include_directories(reduce_common INTERFACE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(reduce_common INTERFACE CCCL::CUB CUDA::cudart)

add_executable(reduce_project_bench src/benchmarks/cub_reduce_project_bench.cu)
target_link_libraries(reduce_project_bench PRIVATE reduce_common nvbench::main)
target_compile_options(reduce_project_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)

# P2-4 Stage A tuning search (50 variants). Requires the C++20 CCCL execution
# environment API (cuda::execution::tune / env / memory_resource composition).
add_executable(reduce_tuning_bench src/benchmarks/cub_reduce_tuning_bench.cu)
target_link_libraries(reduce_tuning_bench PRIVATE reduce_common nvbench::main)
target_compile_options(reduce_tuning_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)
target_compile_features(reduce_tuning_bench PRIVATE cxx_std_20)
set_target_properties(reduce_tuning_bench PROPERTIES CXX_STANDARD 20 CUDA_STANDARD 20)
target_include_directories(reduce_tuning_bench PRIVATE
  "${CCCL_ROOT}/nvbench_helper/nvbench_helper"
  "${CCCL_ROOT}/thrust"
)

# P2-4 boundary expansion probe (decision_P2.md §7). A separate, clearly-labelled
# experimental target that instantiates only the small neighborhood around the
# best in-grid cell v30=(768,7,2) along each axis by one step OFF the frozen
# edge (IPT in {6,7,8}, VEC in {1,2,4}). The frozen 50-variant grid target
# (reduce_tuning_bench) is left unchanged so its declared search space — and
# the 200-cell evidence — are preserved exactly.
add_executable(reduce_boundary_probe_bench src/benchmarks/cub_reduce_boundary_probe_bench.cu)
target_link_libraries(reduce_boundary_probe_bench PRIVATE reduce_common nvbench::main)
target_compile_options(reduce_boundary_probe_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)
target_compile_features(reduce_boundary_probe_bench PRIVATE cxx_std_20)
set_target_properties(reduce_boundary_probe_bench PROPERTIES CXX_STANDARD 20 CUDA_STANDARD 20)
target_include_directories(reduce_boundary_probe_bench PRIVATE
  "${CCCL_ROOT}/nvbench_helper/nvbench_helper"
  "${CCCL_ROOT}/thrust"
)

# P2C Stage C pass-aware coordinate/staged bench (decision_P2C.md §3). Same
# C++20 CCCL execution-environment requirements as reduce_tuning_bench; the
# declared coordinate pairs live in the bench file and change per step (Step 1
# = 150 pairs: fixed single x 50 multi), so the target is rebuilt between
# steps. Only the current step's pairs are instantiated; everything else in the
# frozen search space throws.
add_executable(reduce_passaware_bench src/benchmarks/cub_reduce_passaware_bench.cu)
target_link_libraries(reduce_passaware_bench PRIVATE reduce_common nvbench::main)
target_compile_options(reduce_passaware_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)
target_compile_features(reduce_passaware_bench PRIVATE cxx_std_20)
set_target_properties(reduce_passaware_bench PROPERTIES CXX_STANDARD 20 CUDA_STANDARD 20)
target_include_directories(reduce_passaware_bench PRIVATE
  "${CCCL_ROOT}/nvbench_helper/nvbench_helper"
  "${CCCL_ROOT}/thrust"
)

# P2C-7 probe (decision_P2C.md §9): CUB `not_guaranteed` determinism env
# (NONDETERMINISTIC / atomic single-kernel path). Same build requirements as
# reduce_passaware_bench.
add_executable(reduce_ndeterm_bench src/benchmarks/cub_reduce_ndeterm_bench.cu)
target_link_libraries(reduce_ndeterm_bench PRIVATE reduce_common nvbench::main)
target_compile_options(reduce_ndeterm_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)
target_compile_features(reduce_ndeterm_bench PRIVATE cxx_std_20)
set_target_properties(reduce_ndeterm_bench PROPERTIES CXX_STANDARD 20 CUDA_STANDARD 20)
target_include_directories(reduce_ndeterm_bench PRIVATE
  "${CCCL_ROOT}/nvbench_helper/nvbench_helper"
  "${CCCL_ROOT}/thrust"
)

# P2-5 correctness re-verification (decision_P2.md §5.3): 5 best variants x
# 4 N = 20 cells with std::mt19937(0x12345678) random input. Standalone
# (non-nvbench) executable: correctness is not a measurement, so a single
# process runs all 20 cells and exits 0/1.
add_executable(reduce_p25_correctness src/benchmarks/p25_correctness.cu)
target_link_libraries(reduce_p25_correctness PRIVATE reduce_common)
target_compile_options(reduce_p25_correctness PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)
target_compile_features(reduce_p25_correctness PRIVATE cxx_std_20)
set_target_properties(reduce_p25_correctness PROPERTIES CXX_STANDARD 20 CUDA_STANDARD 20)
target_include_directories(reduce_p25_correctness PRIVATE
  "${CCCL_ROOT}/thrust"
)

# P3 profiling gate target (decision_P3.md §3): standalone single-cell ncu
# entry. Not a benchmark — launches cub::DeviceReduce::Reduce exactly once so
# Nsight Compute can profile that one kernel in isolation (no clock-control
# dependency). Args: --impl default | --tpb N --ipt N --vec N  --n N.
add_executable(reduce_p3_profile src/benchmarks/p3_profiling_target.cu)
target_link_libraries(reduce_p3_profile PRIVATE reduce_common)
target_compile_options(reduce_p3_profile PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)
target_compile_features(reduce_p3_profile PRIVATE cxx_std_20)
set_target_properties(reduce_p3_profile PROPERTIES CXX_STANDARD 20 CUDA_STANDARD 20)
target_include_directories(reduce_p3_profile PRIVATE
  "${CCCL_ROOT}/thrust"
)

add_executable(reduce_correctness_probe src/benchmarks/correctness_probe.cu)
target_link_libraries(reduce_correctness_probe PRIVATE reduce_common)

add_executable(reduce_smoke src/benchmarks/smoke_reduce.cu)
target_link_libraries(reduce_smoke PRIVATE reduce_common)

enable_testing()
add_test(NAME reduce_correctness_cpu_gpu COMMAND reduce_correctness_probe 4096 65536)
set_tests_properties(reduce_correctness_cpu_gpu PROPERTIES LABELS "gpu_smoke")
