# B_strong_cub/index6 final exact-N policy map

- `N=256` -> `DEFAULT`: `CUB_Default`
- `N=1024` -> `PER_N_TUNED`: `multi.ipt_16.tpb_256.vec_4.warp_reductions.load_ldg__single.ipt_10.tpb_1024.vec_1.raking_commutative_only.load_default`
- `N=4096` -> `PER_N_TUNED`: `multi.ipt_16.tpb_256.vec_1.raking_commutative_only.load_default__single.ipt_16.tpb_256.vec_1.raking_commutative_only.load_default`
- `N=16384` -> `DEFAULT`: `CUB_Default`
- `N=65536` -> `PER_N_TUNED`: `multi.ipt_10.tpb_160.vec_1.warp_reductions.load_default__single.ipt_10.tpb_160.vec_1.warp_reductions.load_default`
- `N=262144` -> `PER_N_TUNED`: `multi.ipt_16.tpb_256.vec_1.raking_commutative_only.load_default__single.ipt_16.tpb_256.vec_1.raking_commutative_only.load_default`
- `N=1048576` -> `DEFAULT`: `CUB_Default`
- `N=4194304` -> `PER_N_TUNED`: `multi.ipt_14.tpb_736.vec_1.warp_reductions.load_default__single.ipt_14.tpb_736.vec_1.warp_reductions.load_default`
- `N=16777216` -> `BEST_SINGLE`: `multi.ipt_8.tpb_512.vec_1.raking_commutative_only.load_default__single.ipt_8.tpb_512.vec_1.raking_commutative_only.load_default`
- `N=67108864` -> `PER_N_TUNED`: `multi.ipt_12.tpb_512.vec_4.warp_reductions.load_default__single.ipt_12.tpb_512.vec_4.warp_reductions.load_default`
- `N=268435456` -> `DEFAULT`: `CUB_Default`
- unknown N -> `CUB Default`
