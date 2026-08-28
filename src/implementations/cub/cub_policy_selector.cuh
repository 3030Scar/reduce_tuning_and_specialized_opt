#pragma once

// P0 intentionally uses CUB Default. Public ReducePolicy selectors are added in
// later decision-gated tuning stages; this header reserves the project-side seam.
namespace reduce_harness {
struct CubDefaultPolicyTag {};
}  // namespace reduce_harness
