// P2-3 device-properties probe (L2 / SM count / shared-mem / clock caps).
// Output: JSON to stdout. Compiled standalone with nvcc, no project deps.
#include <cstdio>
#include <cuda_runtime.h>

int main() {
    int n = 0;
    cudaError_t e = cudaGetDeviceCount(&n);
    if (e != cudaSuccess || n < 1) {
        fprintf(stderr, "cudaGetDeviceCount failed: %s\n", cudaGetErrorString(e));
        return 1;
    }
    cudaDeviceProp p{};
    cudaError_t e2 = cudaGetDeviceProperties(&p, 0);
    if (e2 != cudaSuccess) {
        fprintf(stderr, "cudaGetDeviceProperties failed: %s\n", cudaGetErrorString(e2));
        return 1;
    }
    printf("{\n");
    printf("  \"name\": \"%s\",\n", p.name);
    printf("  \"compute_cap\": \"%d.%d\",\n", p.major, p.minor);
    printf("  \"multiprocessors\": %d,\n", p.multiProcessorCount);
    printf("  \"max_threads_per_block\": %d,\n", p.maxThreadsPerBlock);
    printf("  \"max_block_dim\": [%d, %d, %d],\n", p.maxThreadsDim[0], p.maxThreadsDim[1], p.maxThreadsDim[2]);
    printf("  \"shared_memory_per_block_bytes\": %d,\n", p.sharedMemPerBlock);
    printf("  \"shared_memory_per_sm_bytes\": %d,\n", p.sharedMemPerMultiprocessor);
    printf("  \"l2_cache_size_bytes\": %d,\n", p.l2CacheSize);
    printf("  \"memory_bus_width_bits\": %d,\n", p.memoryBusWidth);
    printf("  \"global_memory_bytes\": %llu,\n", (unsigned long long)p.totalGlobalMem);
    printf("  \"warp_size\": %d\n", p.warpSize);
    printf("}\n");
    return 0;
}
