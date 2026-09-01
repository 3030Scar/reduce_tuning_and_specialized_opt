#pragma once

#include <cub/device/device_reduce.cuh>

namespace reduce_harness {

// P0 intentionally uses CUB Default. Public ReducePolicy selectors are added in
// later decision-gated tuning stages; this tag reserves the project-side seam.
struct CubDefaultPolicyTag {};

// P2 Stage A policy selector. Empty, stateless, invocable with
// cuda::compute_capability — satisfies cuda::execution::tune's static_asserts
// (is_empty_v && semiregular && is_invocable_v<Selector, compute_capability>).
// TPB/IPT/VEC are non-type parameters (baked in at compile time); VEC is the
// vec_size item count (2 or 4) per configs/search_spaces/cub_official_v1.yaml.
template <int TPB, int IPT, int VEC>
struct CubTunedPolicySelector {
  [[nodiscard]] _CCCL_HOST_DEVICE constexpr auto operator()(cuda::compute_capability) const -> cub::ReducePolicy {
    const cub::ReducePassPolicy pass{
      TPB, IPT, VEC, cub::BLOCK_REDUCE_WARP_REDUCTIONS, cub::LOAD_DEFAULT};
    return {pass, pass};
  }
};

// P2C Stage C pass-aware policy selector (decision_P2C.md §2.1). Same shape as
// CubTunedPolicySelector but returns a ReducePolicy with the two passes
// UNBOUND: multi_tile = (MTPB,MIPT,MVEC), single_tile = (STPB,SIPT,SVEC).
// CUB dispatch semantics (dispatch_reduce.cuh:983-988) put the crossover gate
// on single_tile (N <= single_tile.tpb * single_tile.ipt), so the two pass
// configurations independently control the bulk-tile grid (multi_tile) and the
// small-N/fold config (single_tile).
template <int MTPB, int MIPT, int MVEC, int STPB, int SIPT, int SVEC>
struct CubPassAwarePolicySelector {
  [[nodiscard]] _CCCL_HOST_DEVICE constexpr auto operator()(cuda::compute_capability) const -> cub::ReducePolicy {
    const cub::ReducePassPolicy multi_tile{
      MTPB, MIPT, MVEC, cub::BLOCK_REDUCE_WARP_REDUCTIONS, cub::LOAD_DEFAULT};
    const cub::ReducePassPolicy single_tile{
      STPB, SIPT, SVEC, cub::BLOCK_REDUCE_WARP_REDUCTIONS, cub::LOAD_DEFAULT};
    return {multi_tile, single_tile};
  }
};

}  // namespace reduce_harness
