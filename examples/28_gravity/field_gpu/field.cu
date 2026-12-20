// Each block reuses one tile of bodies across all its grid points.
__global__ void field_gpu(const double *b, int n, int width, int height, double *out)
{
    __shared__ double bx[CUKF_BLOCK_SIZE], by[CUKF_BLOCK_SIZE], mass[CUKF_BLOCK_SIZE];
    const int t = threadIdx.y * blockDim.x + threadIdx.x;
    const int x = blockIdx.x * blockDim.x + threadIdx.x;
    const int y = blockIdx.y * blockDim.y + threadIdx.y;
    const bool active = x < width && y < height;
    double gx = 0, gy = 0;

    // Even threads outside the grid must load bodies and reach both barriers.
    for (size_t base = 0; base < (size_t)n; base += CUKF_BLOCK_SIZE) {
        const int remaining = n - (int)base;
        const int count = remaining < CUKF_BLOCK_SIZE ? remaining : CUKF_BLOCK_SIZE;
        if (t < count) {
            size_t j = base + t;
            bx[t] = b[j];
            by[t] = b[n + j];
            mass[t] = b[2 * (size_t)n + j];
        }
        __syncthreads();
        if (active) {
            for (int j = 0; j < count; ++j) {
                double dx = bx[j] - x, dy = by[j] - y;
                double r2 = dx * dx + dy * dy + 0.25;
                double scale = mass[j] / (r2 * sqrt(r2));
                gx += dx * scale;
                gy += dy * scale;
            }
        }
        __syncthreads();
    }
    if (active)
        out[(size_t)y * width + x] = sqrt(gx * gx + gy * gy);
}
