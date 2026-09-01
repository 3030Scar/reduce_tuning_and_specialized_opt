#pragma once

#include <cub/device/device_reduce.cuh>

namespace reduce_harness {

struct CubDefaultPolicyTag {};

template <int ThreadsPerBlock, int ItemsPerThread, int VecSize, cub::BlockReduceAlgorithm Algorithm>
struct FixedReducePolicySelector {
  [[nodiscard]] __host__ __device__ constexpr auto
  operator()(cuda::compute_capability) const -> cub::ReducePolicy {
    const cub::ReducePassPolicy pass{
        ThreadsPerBlock,
        ItemsPerThread,
        VecSize,
        Algorithm,
        cub::LOAD_DEFAULT};
    return cub::ReducePolicy{pass, pass};
  }
};

// Stage-B index3 needs the public categorical knobs that the official SUM
// space omits, and needs to express single/multi policies independently.  This
// remains entirely project-side and never changes the pinned CUB source.
template <int MultiThreadsPerBlock,
          int MultiItemsPerThread,
          int MultiVecSize,
          cub::BlockReduceAlgorithm MultiAlgorithm,
          cub::CacheLoadModifier MultiLoad,
          int SingleThreadsPerBlock,
          int SingleItemsPerThread,
          int SingleVecSize,
          cub::BlockReduceAlgorithm SingleAlgorithm,
          cub::CacheLoadModifier SingleLoad>
struct PassAwareReducePolicySelector {
  [[nodiscard]] __host__ __device__ constexpr auto
  operator()(cuda::compute_capability) const -> cub::ReducePolicy {
    const cub::ReducePassPolicy multi{
        MultiThreadsPerBlock,
        MultiItemsPerThread,
        MultiVecSize,
        MultiAlgorithm,
        MultiLoad};
    const cub::ReducePassPolicy single{
        SingleThreadsPerBlock,
        SingleItemsPerThread,
        SingleVecSize,
        SingleAlgorithm,
        SingleLoad};
    return cub::ReducePolicy{multi, single};
  }
};

// Match the pinned CCCL official SUM benchmark exactly for FP32.  The official
// tuning labels are nominal 4-byte policies and are resolved through
// scale_mem_bound before constructing ReducePassPolicy.  Keeping this selector
// separate prevents the P2 diagnostic selector above from silently changing
// meaning.
template <int NominalThreadsPerBlock, int NominalItemsPerThread, int VecSize>
struct OfficialFp32SumPolicySelector {
  [[nodiscard]] __host__ __device__ constexpr auto
  operator()(cuda::compute_capability) const -> cub::ReducePolicy {
    constexpr auto scaled = cub::detail::scale_mem_bound(
        NominalThreadsPerBlock,
        NominalItemsPerThread,
        static_cast<int>(sizeof(float)));
    const cub::ReducePassPolicy pass{
        scaled.threads_per_block,
        scaled.items_per_thread,
        VecSize,
        cub::BLOCK_REDUCE_WARP_REDUCTIONS,
        cub::LOAD_DEFAULT};
    return cub::ReducePolicy{pass, pass};
  }
};

using P1AltWarpPolicy = FixedReducePolicySelector<
    128,
    8,
    1,
    cub::BLOCK_REDUCE_WARP_REDUCTIONS>;

using P1AltRakingPolicy = FixedReducePolicySelector<
    256,
    8,
    1,
    cub::BLOCK_REDUCE_RAKING_COMMUTATIVE_ONLY>;

}  // namespace reduce_harness
