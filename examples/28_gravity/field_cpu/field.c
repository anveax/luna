#include <math.h>
#include <stdint.h>
#include <stdlib.h>

// Three contiguous rows of n doubles: x, y, mass. G = 1, epsilon = 0.5.
void compute_field(const double *b, int n, int width, int height, double *out)
{
    const double *mass = b + 2 * (size_t)n;
    for (int y = 0; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            double gx = 0, gy = 0;
            for (int j = 0; j < n; ++j) {
                double dx = b[j] - x, dy = b[(size_t)n + j] - y;
                double r2 = dx * dx + dy * dy + 0.25;
                double scale = mass[j] / (r2 * sqrt(r2));
                gx += dx * scale;
                gy += dy * scale;
            }
            out[(size_t)y * width + x] = sqrt(gx * gx + gy * gy);
        }
    }
}

void field_cpu(const void *bodies, size_t bytes, int n, int width, int height,
               void **field, size_t *field_size)
{
    if (n <= 0 || width <= 0 || height <= 0 ||
        bytes != 3 * sizeof(double) * n ||
        (size_t)width > SIZE_MAX / sizeof(double) / height)
        exit(EXIT_FAILURE);

    *field_size = sizeof(double) * width * height;
    *field = malloc(*field_size);
    if (!*field)
        exit(EXIT_FAILURE);
    compute_field((const double *)bodies, n, width, height, (double *)*field);
}
