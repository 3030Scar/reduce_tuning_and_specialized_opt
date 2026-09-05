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

add_library(reduce_nvbench_helper OBJECT
  third_party/cccl/nvbench_helper/nvbench_helper/nvbench_helper.cu)
target_include_directories(reduce_nvbench_helper PUBLIC
  "${CCCL_ROOT}/nvbench_helper/nvbench_helper")
target_link_libraries(reduce_nvbench_helper PUBLIC
  CCCL::CUB CCCL::libcudacxx nvbench::nvbench CUDA::curand)

add_library(reduce_common INTERFACE)
target_include_directories(reduce_common INTERFACE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(reduce_common INTERFACE CCCL::CUB CUDA::cudart)

add_executable(reduce_project_bench src/benchmarks/cub_reduce_project_bench.cu)
target_link_libraries(reduce_project_bench PRIVATE reduce_common nvbench::main)
target_compile_options(reduce_project_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)

add_executable(reduce_correctness_probe src/benchmarks/correctness_probe.cu)
target_link_libraries(reduce_correctness_probe PRIVATE reduce_common)

add_executable(reduce_precondition src/benchmarks/precondition_reduce.cu)
target_link_libraries(reduce_precondition PRIVATE reduce_common)

set(P2_POLICY_TARGETS)
function(add_p2_policy_bench target_name tpb ipt vec)
  add_executable(${target_name} src/benchmarks/p2_policy_bench.cu)
  target_link_libraries(${target_name} PRIVATE reduce_common nvbench::main reduce_nvbench_helper)
  target_compile_options(${target_name} PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)
  target_compile_definitions(${target_name} PRIVATE P2_TPB=${tpb} P2_IPT=${ipt} P2_VEC=${vec})
  list(APPEND P2_POLICY_TARGETS ${target_name})
  set(P2_POLICY_TARGETS "${P2_POLICY_TARGETS}" PARENT_SCOPE)
endfunction()

# Explicit target matrix keeps the P2 manifest and binary identity one-to-one.
foreach(tpb IN ITEMS 128 256 512 1024)
  foreach(ipt IN ITEMS 8 16 24)
    foreach(vec IN ITEMS 2 4)
      add_p2_policy_bench(p2_official_t${tpb}_i${ipt}_v${vec} ${tpb} ${ipt} ${vec})
    endforeach()
  endforeach()
endforeach()
foreach(tpb IN ITEMS 64 128 256)
  foreach(ipt IN ITEMS 2 4 8 16)
    add_p2_policy_bench(p2_small_t${tpb}_i${ipt}_v1 ${tpb} ${ipt} 1)
  endforeach()
endforeach()
add_custom_target(p2_policy_benches DEPENDS ${P2_POLICY_TARGETS})

# B_strong_cub/index1 rewrites only this build-tree generated header, builds a
# single exact-policy target, and snapshots the executable before changing the
# next policy.  This keeps third_party/cccl read-only and bounds live storage.
set(B1_GENERATED_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated")
file(MAKE_DIRECTORY "${B1_GENERATED_DIR}")
set(B1_POLICY_CONFIG "${B1_GENERATED_DIR}/b1_policy_config.h")
if(NOT EXISTS "${B1_POLICY_CONFIG}")
  file(WRITE "${B1_POLICY_CONFIG}"
    "#pragma once\n"
    "#define B1_NOMINAL_TPB 128\n"
    "#define B1_NOMINAL_IPT 7\n"
    "#define B1_IPV_POW2 1\n"
    "#define B1_RESOLVED_TPB 128\n"
    "#define B1_RESOLVED_IPT 7\n")
endif()
add_executable(b1_policy_bench src/benchmarks/b1_policy_bench.cu)
target_include_directories(b1_policy_bench PRIVATE "${B1_GENERATED_DIR}")
target_link_libraries(b1_policy_bench PRIVATE reduce_common nvbench::main reduce_nvbench_helper)
target_compile_options(b1_policy_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)

# B/index3 uses one generated project-side header per exact categorical or
# pass-aware policy.  The generated header lives only in the build tree.
set(B3_GENERATED_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated")
set(B3_POLICY_CONFIG "${B3_GENERATED_DIR}/b3_policy_config.h")
if(NOT EXISTS "${B3_POLICY_CONFIG}")
  file(WRITE "${B3_POLICY_CONFIG}"
    "#pragma once\n"
    "#define B3_MULTI_TPB 512\n"
    "#define B3_MULTI_IPT 8\n"
    "#define B3_MULTI_VEC 2\n"
    "#define B3_MULTI_ALGORITHM 0\n"
    "#define B3_MULTI_LOAD 0\n"
    "#define B3_SINGLE_TPB 512\n"
    "#define B3_SINGLE_IPT 8\n"
    "#define B3_SINGLE_VEC 2\n"
    "#define B3_SINGLE_ALGORITHM 0\n"
    "#define B3_SINGLE_LOAD 0\n")
endif()
add_executable(b3_policy_bench src/benchmarks/b3_policy_bench.cu)
target_include_directories(b3_policy_bench PRIVATE "${B3_GENERATED_DIR}")
target_link_libraries(b3_policy_bench PRIVATE reduce_common nvbench::main reduce_nvbench_helper)
target_compile_options(b3_policy_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)

# B/index4 materializes the independently confirmed exact-N map in a generated
# build-tree header. Unknown N always stays on the native CUB Default path.
set(B4_DISPATCH_CONFIG "${B3_GENERATED_DIR}/b4_dispatch_config.h")
if(NOT EXISTS "${B4_DISPATCH_CONFIG}")
  file(WRITE "${B4_DISPATCH_CONFIG}"
    "#pragma once\n#define B4_IMPLEMENTATION 0\n"
    "#define B4_FAST_MULTI_TPB 512\n#define B4_FAST_MULTI_IPT 8\n#define B4_FAST_MULTI_VEC 1\n#define B4_FAST_MULTI_ALGORITHM 1\n#define B4_FAST_MULTI_LOAD 0\n"
    "#define B4_FAST_SINGLE_TPB 512\n#define B4_FAST_SINGLE_IPT 8\n#define B4_FAST_SINGLE_VEC 1\n#define B4_FAST_SINGLE_ALGORITHM 1\n#define B4_FAST_SINGLE_LOAD 0\n")
  foreach(n IN ITEMS 256 1024 4096 16384 65536 262144 1048576 4194304 16777216 67108864 268435456)
    file(APPEND "${B4_DISPATCH_CONFIG}"
      "#define B4_N_${n}_USE_DEFAULT 1\n"
      "#define B4_N_${n}_MULTI_TPB 256\n#define B4_N_${n}_MULTI_IPT 16\n#define B4_N_${n}_MULTI_VEC 4\n#define B4_N_${n}_MULTI_ALGORITHM 0\n#define B4_N_${n}_MULTI_LOAD 1\n"
      "#define B4_N_${n}_SINGLE_TPB 256\n#define B4_N_${n}_SINGLE_IPT 16\n#define B4_N_${n}_SINGLE_VEC 4\n#define B4_N_${n}_SINGLE_ALGORITHM 0\n#define B4_N_${n}_SINGLE_LOAD 1\n")
  endforeach()
endif()
add_executable(b4_dispatch_bench src/benchmarks/b4_dispatch_bench.cu)
target_include_directories(b4_dispatch_bench PRIVATE "${B3_GENERATED_DIR}")
target_link_libraries(b4_dispatch_bench PRIVATE reduce_common nvbench::main reduce_nvbench_helper)
target_compile_options(b4_dispatch_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)

set(B5_FINAL_CONFIG "${B3_GENERATED_DIR}/b5_final_config.h")
file(WRITE "${B5_FINAL_CONFIG}" "#pragma once\n#error b5_final_config.h must be generated by runner/reduce_harness/b5.py before building b5_final_bench\n")
add_executable(b5_final_bench src/benchmarks/b5_final_bench.cu)
target_include_directories(b5_final_bench PRIVATE "${B3_GENERATED_DIR}")
target_link_libraries(b5_final_bench PRIVATE reduce_common nvbench::main reduce_nvbench_helper)
target_compile_options(b5_final_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)

# C_weak_regime/index4 writes this project-side generated header only after
# parsing frozen C/index1/B/index3 evidence. The benchmark contains exactly
# the four decision-authorized comparators; it is not a policy-search target.
set(C4_GENERATED_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated")
set(C4_DISPATCH_CONFIG "${C4_GENERATED_DIR}/c4_dispatch_config.h")
if(NOT EXISTS "${C4_DISPATCH_CONFIG}")
  file(WRITE "${C4_DISPATCH_CONFIG}"
    "#pragma once\n"
    "#define C4_EXTENDED_TPB 448\n#define C4_EXTENDED_IPT 16\n#define C4_EXTENDED_VEC 2\n#define C4_EXTENDED_ALGORITHM 0\n#define C4_EXTENDED_LOAD 1\n"
    "#define C4_OFFICIAL_TPB 512\n#define C4_OFFICIAL_IPT 8\n#define C4_OFFICIAL_VEC 2\n#define C4_OFFICIAL_ALGORITHM 0\n#define C4_OFFICIAL_LOAD 0\n"
    "#define C4_FAST_TPB 512\n#define C4_FAST_IPT 8\n#define C4_FAST_VEC 1\n#define C4_FAST_ALGORITHM 1\n#define C4_FAST_LOAD 0\n"
    "#define C4_IMPLEMENTATION 0\n")
endif()
add_executable(c4_dispatch_bench src/benchmarks/c4_dispatch_bench.cu)
target_include_directories(c4_dispatch_bench PRIVATE "${C4_GENERATED_DIR}")
target_link_libraries(c4_dispatch_bench PRIVATE reduce_common nvbench::main reduce_nvbench_helper)
target_compile_options(c4_dispatch_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)

# C/index5 uses only the frozen Fast-Track policy plus CUB Default. The
# generated header fixes one permitted element offset per exact adapter binary.
set(C5_GENERATED_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated")
set(C5_ALIGNMENT_CONFIG "${C5_GENERATED_DIR}/c5_alignment_config.h")
if(NOT EXISTS "${C5_ALIGNMENT_CONFIG}")
  file(WRITE "${C5_ALIGNMENT_CONFIG}"
    "#pragma once\n"
    "#define C5_FAST_TPB 512\n#define C5_FAST_IPT 8\n#define C5_FAST_VEC 1\n#define C5_FAST_ALGORITHM 1\n#define C5_FAST_LOAD 0\n"
    "#define C5_IMPLEMENTATION 0\n#define C5_INPUT_OFFSET 0\n")
endif()
add_executable(c5_alignment_bench src/benchmarks/c5_alignment_bench.cu)
target_include_directories(c5_alignment_bench PRIVATE "${C5_GENERATED_DIR}")
target_link_libraries(c5_alignment_bench PRIVATE reduce_common nvbench::main reduce_nvbench_helper)
target_compile_options(c5_alignment_bench PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:--extended-lambda>)

# C_weak_regime/index8 is deliberately independent of CUB/NVBench: it measures
# only a device-to-device streaming copy with CUDA events.
add_executable(c8_memory_bandwidth src/benchmarks/c8_memory_bandwidth.cu)
target_link_libraries(c8_memory_bandwidth PRIVATE reduce_common)

# F_final_validation/index1: independent historical teaching baselines.
add_executable(classic_reduce_bench src/benchmarks/classic_reduce_bench.cu)
target_link_libraries(classic_reduce_bench PRIVATE reduce_common)

# F_final_validation/index3: semantic closure for the existing single-threaded
# CPU serial reference.  This target deliberately has no CUDA, CUB, NVBench,
# OpenMP, SIMD, or policy-search dependency; it changes only the accumulator
# from the historical FP64 reference to strict FP32.
add_executable(c0_fp32_serial src/benchmarks/c0_fp32_serial.cpp)

# F_final_validation/index2 (whose decision names the G optional extension)
# measures the already-frozen G0--G9 algorithms through the same pinned
# NVBench dependency as the CUB experiments.  This is deliberately a single
# binary: every benchmark entry below is a fixed existing implementation, not
# a tuning dimension.
add_executable(classic_reduce_nvbench src/benchmarks/classic_reduce_bench.cu)
target_compile_definitions(classic_reduce_nvbench PRIVATE CLASSIC_REDUCE_NVBENCH=1)
target_link_libraries(classic_reduce_nvbench PRIVATE reduce_common nvbench::main)

add_executable(reduce_smoke src/benchmarks/smoke_reduce.cu)
target_link_libraries(reduce_smoke PRIVATE reduce_common)

enable_testing()
add_test(NAME reduce_correctness_cpu_gpu COMMAND reduce_correctness_probe 4096 65536)
set_tests_properties(reduce_correctness_cpu_gpu PROPERTIES LABELS "gpu_smoke")
