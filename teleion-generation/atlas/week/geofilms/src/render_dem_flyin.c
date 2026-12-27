/*
 * render_dem_flyin.c — Real 1920x1080 3D perspective terrain fly-in renderer
 * Reads real USGS 3DEP DEM uint16 heightfields (128x128) + registered USGS NAIP RGB textures (512x512).
 * Streams raw RGB24 frames to stdout for direct FFmpeg encoding (zero temp frame bloat, <20 MB RAM).
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define W 1920
#define H 1080
#define DEM_N 128
#define TEX_N 512

typedef struct {
    float h[DEM_N * DEM_N];      /* normalized 0..1 elevation */
    float nx[DEM_N * DEM_N];     /* surface normal x */
    float ny[DEM_N * DEM_N];     /* surface normal y (up) */
    float nz[DEM_N * DEM_N];     /* surface normal z */
    uint8_t tex[TEX_N * TEX_N * 3];
    float min_m;
    float max_m;
    float exag;
} Level;

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

static inline float smoothstep(float a, float b, float x) {
    float t = clampf((x - a) / (b - a), 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

static int load_level(Level *L, const char *dem_path, const char *rgb_path, float min_m, float max_m, float exag) {
    FILE *fd = fopen(dem_path, "rb");
    if (!fd) { fprintf(stderr, "Cannot open DEM: %s\n", dem_path); return 0; }
    uint16_t raw[DEM_N * DEM_N];
    if (fread(raw, sizeof(uint16_t), DEM_N * DEM_N, fd) != DEM_N * DEM_N) {
        fclose(fd); return 0;
    }
    fclose(fd);

    FILE *ft = fopen(rgb_path, "rb");
    if (!ft) { fprintf(stderr, "Cannot open RGB: %s\n", rgb_path); return 0; }
    if (fread(L->tex, 1, TEX_N * TEX_N * 3, ft) != TEX_N * TEX_N * 3) {
        fclose(ft); return 0;
    }
    fclose(ft);

    L->min_m = min_m;
    L->max_m = max_m;
    L->exag = exag;

    for (int i = 0; i < DEM_N * DEM_N; i++) {
        L->h[i] = (float)raw[i] / 65535.0f;
    }
    /* Compute crisp terrain normals from real DEM gradients */
    for (int y = 0; y < DEM_N; y++) {
        int ym = y > 0 ? y - 1 : 0;
        int yp = y < DEM_N - 1 ? y + 1 : DEM_N - 1;
        for (int x = 0; x < DEM_N; x++) {
            int xm = x > 0 ? x - 1 : 0;
            int xp = x < DEM_N - 1 ? x + 1 : DEM_N - 1;
            float dhdx = (L->h[y * DEM_N + xp] - L->h[y * DEM_N + xm]) * exag * 16.0f;
            float dhdz = (L->h[yp * DEM_N + x] - L->h[ym * DEM_N + x]) * exag * 16.0f;
            float nx = -dhdx, ny = 1.0f, nz = -dhdz;
            float inv = 1.0f / sqrtf(nx * nx + ny * ny + nz * nz);
            L->nx[y * DEM_N + x] = nx * inv;
            L->ny[y * DEM_N + x] = ny * inv;
            L->nz[y * DEM_N + x] = nz * inv;
        }
    }
    return 1;
}

static inline void sample_level(const Level *L, float u, float v, float *out_h, float *out_r, float *out_g, float *out_b) {
    float fu = clampf(u, 0.0f, 0.9999f);
    float fv = clampf(v, 0.0f, 0.9999f);

    float dx = fu * (DEM_N - 1);
    float dy = fv * (DEM_N - 1);
    int x0 = (int)dx, y0 = (int)dy;
    int x1 = x0 + 1 < DEM_N ? x0 + 1 : DEM_N - 1;
    int y1 = y0 + 1 < DEM_N ? y0 + 1 : DEM_N - 1;
    float wx = dx - x0, wy = dy - y0;

    int i00 = y0 * DEM_N + x0, i10 = y0 * DEM_N + x1;
    int i01 = y1 * DEM_N + x0, i11 = y1 * DEM_N + x1;
    float h = (L->h[i00] * (1 - wx) + L->h[i10] * wx) * (1 - wy)
            + (L->h[i01] * (1 - wx) + L->h[i11] * wx) * wy;
    float nx = (L->nx[i00] * (1 - wx) + L->nx[i10] * wx) * (1 - wy)
             + (L->nx[i01] * (1 - wx) + L->nx[i11] * wx) * wy;
    float ny = (L->ny[i00] * (1 - wx) + L->ny[i10] * wx) * (1 - wy)
             + (L->ny[i01] * (1 - wx) + L->ny[i11] * wx) * wy;
    float nz = (L->nz[i00] * (1 - wx) + L->nz[i10] * wx) * (1 - wy)
             + (L->nz[i01] * (1 - wx) + L->nz[i11] * wx) * wy;

    /* Bilinear NAIP texture sample */
    float tx = fu * (TEX_N - 1);
    float ty = fv * (TEX_N - 1);
    int tx0 = (int)tx, ty0 = (int)ty;
    int tx1 = tx0 + 1 < TEX_N ? tx0 + 1 : TEX_N - 1;
    int ty1 = ty0 + 1 < TEX_N ? ty0 + 1 : TEX_N - 1;
    float twx = tx - tx0, twy = ty - ty0;

    const uint8_t *p00 = &L->tex[(ty0 * TEX_N + tx0) * 3];
    const uint8_t *p10 = &L->tex[(ty0 * TEX_N + tx1) * 3];
    const uint8_t *p01 = &L->tex[(ty1 * TEX_N + tx0) * 3];
    const uint8_t *p11 = &L->tex[(ty1 * TEX_N + tx1) * 3];

    float tr = ((p00[0] * (1 - twx) + p10[0] * twx) * (1 - twy) + (p01[0] * (1 - twx) + p11[0] * twx) * twy) / 255.0f;
    float tg = ((p00[1] * (1 - twx) + p10[1] * twx) * (1 - twy) + (p01[1] * (1 - twx) + p11[1] * twx) * twy) / 255.0f;
    float tb = ((p00[2] * (1 - twx) + p10[2] * twx) * (1 - twy) + (p01[2] * (1 - twx) + p11[2] * twx) * twy) / 255.0f;

    /* Warm directional sunlight from NW (315 deg) + cool sky ambient */
    float ndl = clampf(nx * (-0.62f) + ny * 0.64f + nz * (-0.45f), 0.0f, 1.0f);
    float shade = 0.42f + 0.88f * ndl;

    /* Subtle topographic contour lines every 8% of vertical relief */
    float contour_phase = fabsf(fmodf(h * 12.0f + 0.5f, 1.0f) - 0.5f);
    float contour = contour_phase < 0.028f ? 0.14f : 0.0f;

    *out_h = h;
    *out_r = clampf(tr * shade + contour * 0.95f, 0.0f, 1.0f);
    *out_g = clampf(tg * shade + contour * 0.78f, 0.0f, 1.0f);
    *out_b = clampf(tb * shade + contour * 0.48f, 0.0f, 1.0f);
}

static void render_terrain_frame(uint8_t *fb, const Level *L, float cam_u, float cam_v, float cam_alt, float yaw, float horizon_y, float elev_scale) {
    /* Paint crisp atmospheric gradient sky */
    for (int y = 0; y < H; y++) {
        float t = (float)y / (float)H;
        float sky_t = clampf(t / 0.58f, 0.0f, 1.0f);
        uint8_t sr = (uint8_t)(10 + sky_t * 28);
        uint8_t sg = (uint8_t)(16 + sky_t * 42);
        uint8_t sb = (uint8_t)(28 + sky_t * 62);
        uint8_t *row = fb + (size_t)y * W * 3;
        for (int x = 0; x < W; x++) {
            row[x * 3 + 0] = sr;
            row[x * 3 + 1] = sg;
            row[x * 3 + 2] = sb;
        }
    }

    float sin_y = sinf(yaw), cos_y = cosf(yaw);
    float fov_half = 0.68f;
    float focal = 920.0f;

    int ybuf[W];
    for (int x = 0; x < W; x++) ybuf[x] = H;

    /* Front-to-back perspective slices (real 3D terrain projection) */
    float z = 0.014f;
    float dz = 0.0014f;
    for (int step = 0; step < 340 && z < 0.96f; step++) {
        /* Left & right ray endpoints at depth z */
        float fx = sin_y * z, fy = -cos_y * z;
        float rx = cos_y * z * fov_half, ry = sin_y * z * fov_half;
        float plx = cam_u + fx - rx, ply = cam_v + fy - ry;
        float prx = cam_u + fx + rx, pry = cam_v + fy + ry;
        float du = (prx - plx) / (float)W;
        float dv = (pry - ply) / (float)W;

        float fog = smoothstep(0.32f, 0.92f, z);
        float inv_z = focal / (z * 14.0f + 0.05f);

        for (int x = 0; x < W; x++) {
            float u = plx + du * x;
            float v = ply + dv * x;
            if (u < 0.002f || u > 0.998f || v < 0.002f || v > 0.998f) continue;

            float h, cr, cg, cb;
            sample_level(L, u, v, &h, &cr, &cg, &cb);
            float sy_f = horizon_y + (cam_alt - h * elev_scale) * inv_z;
            int sy = (int)sy_f;
            if (sy < 0) sy = 0;
            if (sy < ybuf[x]) {
                /* Blend atmospheric horizon haze */
                float r = cr * (1.0f - fog) + 0.14f * fog;
                float g = cg * (1.0f - fog) + 0.22f * fog;
                float b = cb * (1.0f - fog) + 0.34f * fog;
                uint8_t br = (uint8_t)clampf(r * 255.0f, 0.0f, 255.0f);
                uint8_t bg = (uint8_t)clampf(g * 255.0f, 0.0f, 255.0f);
                uint8_t bb = (uint8_t)clampf(b * 255.0f, 0.0f, 255.0f);
                for (int py = sy; py < ybuf[x]; py++) {
                    uint8_t *px = fb + ((size_t)py * W + x) * 3;
                    px[0] = br; px[1] = bg; px[2] = bb;
                }
                ybuf[x] = sy;
            }
        }
        z += dz;
        dz *= 1.0075f;
    }

    /* Subtle dark cinematic vignette along bottom edge for broadcast lower-third legibility */
    for (int y = H - 220; y < H; y++) {
        float k = 1.0f - 0.58f * smoothstep((float)(H - 220), (float)H, (float)y);
        uint8_t *row = fb + (size_t)y * W * 3;
        for (int i = 0; i < W * 3; i++) {
            row[i] = (uint8_t)(row[i] * k);
        }
    }
}

int main(int argc, char **argv) {
    /*
     * Usage:
     *   render_dem_flyin <mode: flyin|hold> <num_frames> <dem0> <rgb0> ... <dem4> <rgb4>
     */
    if (argc < 13) {
        fprintf(stderr, "Usage: %s <flyin|hold> <frames> <dem0> <rgb0> ... <dem4> <rgb4>\n", argv[0]);
        return 2;
    }
    int is_hold = (strcmp(argv[1], "hold") == 0);
    int n_frames = atoi(argv[2]);

    Level levels[5];
    float exags[5] = { 1.45f, 1.55f, 1.65f, 1.75f, 1.85f };
    for (int i = 0; i < 5; i++) {
        if (!load_level(&levels[i], argv[3 + i * 2], argv[4 + i * 2], 0.0f, 1000.0f, exags[i])) {
            return 1;
        }
    }

    uint8_t *fbA = (uint8_t *)malloc((size_t)W * H * 3);
    uint8_t *fbB = (uint8_t *)malloc((size_t)W * H * 3);
    if (!fbA || !fbB) return 1;

    for (int f = 0; f < n_frames; f++) {
        float t = (n_frames > 1) ? (float)f / (float)(n_frames - 1) : 0.0f;
        if (is_hold) {
            /* Gentle sweeping hero reveal over Level 4 (6.2 km Hoover Dam / Boulder Basin) */
            float yaw = -0.18f + 0.36f * t;
            float cam_u = 0.50f - sinf(yaw) * 0.24f;
            float cam_v = 0.68f + cosf(yaw) * 0.14f;
            float cam_alt = 1.05f + 0.24f * t;
            render_terrain_frame(fbA, &levels[4], cam_u, cam_v, cam_alt, yaw, 255.0f + 35.0f * t, 0.42f);
            fwrite(fbA, 1, (size_t)W * H * 3, stdout);
        } else {
            /* 5-level dive: 0 -> 1 -> 2 -> 3 -> 4 with smooth crossfade during last 22% of each stage */
            float stage_f = t * 4.999f;
            int lvl = (int)stage_f;
            if (lvl > 4) lvl = 4;
            float local = stage_f - (float)lvl;

            float cam_v = 0.88f - 0.28f * local;
            float cam_u = 0.50f + 0.06f * sinf(t * 4.2f);
            float cam_alt = 1.48f - 0.44f * local;
            float yaw = 0.10f * sinf(t * 3.1f);
            float horizon = 210.0f + 75.0f * local;

            render_terrain_frame(fbA, &levels[lvl], cam_u, cam_v, cam_alt, yaw, horizon, 0.38f + 0.04f * lvl);

            if (lvl < 4 && local > 0.78f) {
                float blend = smoothstep(0.78f, 1.0f, local);
                render_terrain_frame(fbB, &levels[lvl + 1], 0.50f, 0.88f, 1.48f, yaw, 210.0f, 0.38f + 0.04f * (lvl + 1));
                size_t nbytes = (size_t)W * H * 3;
                float inv_b = 1.0f - blend;
                for (size_t i = 0; i < nbytes; i++) {
                    fbA[i] = (uint8_t)(fbA[i] * inv_b + fbB[i] * blend);
                }
            }
            fwrite(fbA, 1, (size_t)W * H * 3, stdout);
        }
    }

    free(fbA);
    free(fbB);
    return 0;
}
