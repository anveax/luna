// Time the same fragment functions without LuNA startup, I/O or allocation.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

extern "C" void compute_field(const double *, int, int, int, double *);

#ifdef __CUDACC__
#include <cuda_runtime.h>
#define CUKF_BLOCK_SIZE (BLOCK_X * BLOCK_Y)
#include "field_gpu/field.cu"

static void check(cudaError_t status)
{
    if (status != cudaSuccess) {
        fprintf(stderr, "%s\n", cudaGetErrorString(status));
        exit(1);
    }
}
#endif

static double median(std::vector<double> &times)
{
    std::sort(times.begin(), times.end());
    return (times[(times.size()-1)/2] + times[times.size()/2]) / 2;
}

static void save(const char *path, const std::vector<double> &values)
{
    FILE *f = fopen(path, "wb");
    if (!f || fwrite(values.data(), sizeof(double), values.size(), f) != values.size()
        || fclose(f))
        exit(1);
}

int main(int argc, char **argv)
{
    if (argc != 5) return 1;
    int w = atoi(argv[1]), h = atoi(argv[2]), n = atoi(argv[3]), runs = atoi(argv[4]);
    if (w <= 0 || h <= 0 || n <= 0 || runs <= 0) return 1;
    std::vector<double> b(3ull*n), out((size_t)w*h), times;
    FILE *f = fopen("bodies.bin", "rb");
    if (!f || fread(b.data(), sizeof(double), b.size(), f) != b.size()) return 1;
    fclose(f);

    using Clock = std::chrono::steady_clock;
    for (int i = 0; i <= runs; ++i) {
        auto start = Clock::now();
        compute_field(b.data(), n, w, h, out.data());
        std::chrono::duration<double, std::milli> elapsed = Clock::now() - start;
        if (i) times.push_back(elapsed.count());
    }
    save("direct_cpu.bin", out);
    printf("%.9g\n", median(times));

#ifdef __CUDACC__
    double *input, *output;
    size_t bytes = b.size() * sizeof(double), result_bytes = out.size() * sizeof(double);
    check(cudaMalloc(&input, bytes));
    check(cudaMalloc(&output, result_bytes));
    check(cudaMemcpy(input, b.data(), bytes, cudaMemcpyHostToDevice));
    dim3 block(BLOCK_X, BLOCK_Y), grid((w-1)/BLOCK_X+1, (h-1)/BLOCK_Y+1);
    cudaEvent_t start, stop;
    check(cudaEventCreate(&start));
    check(cudaEventCreate(&stop));
    times.clear();
    for (int i = 0; i <= runs; ++i) {
        check(cudaEventRecord(start));
        field_gpu<<<grid, block>>>(input, n, w, h, output);
        check(cudaGetLastError());
        check(cudaEventRecord(stop));
        check(cudaEventSynchronize(stop));
        float ms;
        check(cudaEventElapsedTime(&ms, start, stop));
        if (i) times.push_back(ms);
    }
    check(cudaMemcpy(out.data(), output, result_bytes, cudaMemcpyDeviceToHost));
    save("direct_gpu.bin", out);
    printf("%.9g\n", median(times));
    check(cudaEventDestroy(start));
    check(cudaEventDestroy(stop));
    check(cudaFree(input));
    check(cudaFree(output));
#endif
}
