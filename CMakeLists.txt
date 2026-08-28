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

add_executable(reduce_correctness_probe src/benchmarks/correctness_probe.cu)
target_link_libraries(reduce_correctness_probe PRIVATE reduce_common)

add_executable(reduce_smoke src/benchmarks/smoke_reduce.cu)
target_link_libraries(reduce_smoke PRIVATE reduce_common)

enable_testing()
add_test(NAME reduce_correctness_cpu_gpu COMMAND reduce_correctness_probe 4096 65536)
set_tests_properties(reduce_correctness_cpu_gpu PROPERTIES LABELS "gpu_smoke")
