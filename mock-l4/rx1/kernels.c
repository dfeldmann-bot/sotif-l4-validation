/* RX-1 encounter kernels (SPEC 5), exact and fast. SI units. Wrapper and validation: kernels.py.
 * Variables, caps, kernels K1-K5 and injury curves follow SPEC 5 literally. No -ffast-math. */
#define _GNU_SOURCE
#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>

#define NVAR 10
#define NFAC 8
#define LINE 9
#define NLINE 3601      /* contracts.LINE_U: -9 ... 9 */
#define BLOCK 65536     /* encounters per random stream */
#define V_FLOOR_KMH 5.0
#define T_HB 2.0
#define MPH 0.44704     /* m/s */
#define MAX_THREADS 64

enum { CROSSING = 1, REAR_END, OBSTACLE, LATERAL, FALSE_START };
enum { CONSTV = 0, NORMAL, LOGNORMAL, UNIFORM };
enum { PED = 1, CYC, OCC_REAR_FRONT, OCC_FRONT_FRONT };

typedef struct {
    int32_t kernel, injury;
    int32_t vtype[NVAR];
    double p1[NVAR], p2[NVAR], lo[NVAR], hi[NVAR];
    double chol[NVAR][NVAR];
    double p_on[NFAC], p_off[NFAC];
    int32_t parent[NFAC];
    double mult[NFAC][NVAR];
    double cap, cap_f[NFAC], p_cap[NFAC];
    double beta, L_e, L_p;
    int32_t hb_event;           /* hb is true in every row */
    const double *line_table;   /* NULL = identity */
} Params;

typedef struct { double g, v_imp, ps, pf; int hb, coll; } Out;

/* ---- injury (SPEC 5) ------------------------------------------------------------------------------- */

static double logistic(double t) { return 1.0 / (1.0 + exp(-t)); }

/* occupant curve with its value at zero removed; dv in mph */
static double occ(double a, double b, double dv)
{
    double p0 = logistic(a);
    return (logistic(a + b * dv) - p0) / (1.0 - p0);
}

/* v in m/s, age in years (used by PED and CYC only) */
static void injury(int kind, double v, double age, double *ps, double *pf)
{
    if (kind == PED || kind == CYC) {
        double k = v * 3.6;
        if (k < V_FLOOR_KMH) { *ps = *pf = 0.0; return; }
        if (kind == PED) {
            *ps = logistic(-6.190 + 0.078 * k + 0.038 * age);
            *pf = logistic(-10.204 + 0.099 * k + 0.053 * age);
        } else {
            *ps = logistic(-7.467 + 0.079 * k + 0.047 * age);
            *pf = logistic(-10.674 + 0.100 * k + 0.053 * age);
        }
        return;
    }
    double dv = fmin(v / 2.0 / MPH, 40.0);
    double fs = occ(-6.9774, 0.1620, dv), ff = occ(-9.0422, 0.1571, dv);
    double os = fs, of = ff;    /* partner of the front occupant */
    if (kind == OCC_REAR_FRONT) {
        os = occ(-8.0329, 0.1793, dv);
        of = occ(-12.1982, 0.2255, dv);
    }
    *ps = 1.0 - (1.0 - os) * (1.0 - fs);
    *pf = 1.0 - (1.0 - of) * (1.0 - ff);
}

/* ---- kernels on final variables -------------------------------------------------------------------- */

static void crossing(const Params *p, const double *x, Out *o)
{
    double v0 = x[0], s0 = x[1], t_arr = x[2], v_act = x[3], W = x[4], y_open = x[5];
    double t_sys = x[6], a = x[7], D = x[9];
    double t_vis = fmax(0.0, t_arr - y_open / v_act);
    double t_b = fmax(t_vis, fmax(0.0, (s0 - D) / v0)) + t_sys;
    double t_e = s0 / v0, t_out = t_arr + (W + p->L_p) / v_act;
    double vz = v0, tz = t_e;
    if (t_b < t_e) {
        double r = v0 * v0 - 2.0 * a * (s0 - v0 * t_b);
        vz = sqrt(fmax(r, 0.0));
        tz = t_b + (v0 - vz) / a;
    }
    double t_l = p->L_e == 0.0 ? tz : tz + (W + p->L_e) / fmax(vz, 1.0);
    double g1 = s0 - v0 * t_b - v0 * v0 / (2.0 * a);     /* <= 0: the ego vehicle enters the zone */
    o->g = fmax(g1, v0 * fmax(t_arr - t_l, tz - t_out));
    o->coll = o->g <= 0.0;
    o->v_imp = sqrt(vz * vz + v_act * v_act);          /* closing speed at right angles */
    o->hb = g1 <= 0.0 && t_arr - T_HB < t_l && tz <= t_out;
}

/* Ego brakes at a_e for t_e = min(T_b, v/a_e); follower brakes at a_f from t_r to standstill at t_s.
 * Between the breakpoints 0, t_e, t_r, t_s the relative speed w = v_ego - v_follower is linear, so the gap
 * is quadratic: its minimum is at a breakpoint or where w changes sign from - to +. After t_s the gap cannot
 * shrink. In the first piece that reaches 0, gap(tau) = g1 + w1 tau + c tau^2/2 with g1 > 0 has the smallest
 * positive root 2 g1/(sqrt(disc) - w1), disc = w1^2 - 2 c g1, and the closing speed there is sqrt(disc). */
static void rear_end(const Params *p, const double *x, Out *o)
{
    (void)p;
    double v = x[0], h = x[1], a_e = x[2], T_b = x[3], x5 = x[5], a_f = x[6], t_r = x[9];
    double t_e = fmin(T_b, v / a_e), t_s = t_r + v / a_f;
    double v_low = fmax(v - a_e * t_e, 0.0), x_low = v * t_e - 0.5 * a_e * t_e * t_e;
    double t[4] = { 0.0, fmin(t_e, t_r), fmax(t_e, t_r), t_s };
    if (t_e > t_s) { t[2] = t_s; t[3] = t_e; }
    double g1 = h * v, w1 = 0.0, gmin = g1, v_hit = 0.0;
    int hit = 0;
    for (int i = 1; i < 4 && t[i - 1] < t_s; i++) {
        double t2 = fmin(t[i], t_s), dt = t2 - t[i - 1];
        if (dt <= 0.0) continue;
        double xe = t2 <= t_e ? v * t2 - 0.5 * a_e * t2 * t2 : x_low + v_low * (t2 - t_e);
        double ve = t2 <= t_e ? v - a_e * t2 : v_low;
        double b = fmax(t2 - t_r, 0.0);
        double xf = v * t2 - 0.5 * a_f * b * b;
        double vf = v - a_f * b;
        double g2 = h * v + xe - xf, w2 = ve - vf;
        double low = g2;
        if (w1 < 0.0 && w2 > 0.0)
            low = fmin(low, g1 + 0.5 * w1 * dt * (-w1 / (w2 - w1)));
        if (!hit && low <= 0.0) {
            v_hit = sqrt(fmax(w1 * w1 - 2.0 * (w2 - w1) / dt * g1, 0.0));
            hit = 1;
        }
        gmin = fmin(gmin, low);
        g1 = g2;
        w1 = w2;
    }
    o->g = fmax(gmin, -x5);
    o->coll = o->g <= 0.0;
    o->v_imp = v_hit;
    o->hb = 1;
}

static void obstacle(const Params *p, const double *x, Out *o)
{
    (void)p;
    double v0 = x[0], s0 = x[1], v_lead = x[2], D_sight = x[3], x5 = x[5], t_sys = x[6], a = x[7], D = x[9];
    double u = v0 - v_lead, d = fmin(s0, fmin(D, D_sight));
    if (u <= 0.0) {
        o->g = fmax(d, -x5);    /* -x5 as in the closing branch, so that g is continuous at u = 0 */
        o->coll = o->g <= 0.0;
        o->v_imp = 0.0;
        o->hb = 0;
        return;
    }
    double rem = d - u * t_sys;
    o->g = fmax(rem - u * u / (2.0 * a), -x5);
    o->coll = o->g <= 0.0;
    o->v_imp = rem <= 0.0 ? u : sqrt(fmax(0.0, u * u - 2.0 * a * rem));
    o->hb = x5 > 0.0 && (o->g < 1.0 || u * u > 10.0 * fmax(rem, 1e-9));
}

static void lateral(const Params *p, const double *x, Out *o)
{
    (void)p;
    double v0 = x[0], m = x[1], v_lat = x[2], a_lat = x[3], v_other = x[4], x5 = x[5], t_c = x[9];
    double y = 0.5 + v_lat * t_c + v_lat * v_lat / (2.0 * a_lat);
    o->g = fmax(m - y, -x5);
    o->coll = o->g <= 0.0;
    o->v_imp = v0 + v_other;
    o->hb = 1;
}

static void false_start(const Params *p, const double *x, Out *o)
{
    (void)p;
    double s0 = x[0], a_s = x[1], t_clear = x[2], x5 = x[5], a = x[7], t_ov = x[9];
    double d1 = 0.5 * a_s * t_ov * t_ov, v1 = a_s * t_ov;
    double vz, tz;
    if (d1 >= s0) {
        vz = sqrt(2.0 * a_s * s0);
        tz = sqrt(2.0 * s0 / a_s);
    } else {
        double r = v1 * v1 - 2.0 * a * (s0 - d1);
        vz = sqrt(fmax(r, 0.0));
        tz = t_ov + (v1 - vz) / a;
    }
    o->g = fmax(fmax(s0 - d1 - v1 * v1 / (2.0 * a), v1 * (tz - t_clear)), -x5);
    o->coll = o->g <= 0.0;
    o->v_imp = vz;
    o->hb = 1;
}

static void eval_one(const Params *p, const double *x, Out *o)
{
    switch (p->kernel) {
    case CROSSING: crossing(p, x, o); break;
    case REAR_END: rear_end(p, x, o); break;
    case OBSTACLE: obstacle(p, x, o); break;
    case LATERAL: lateral(p, x, o); break;
    default: false_start(p, x, o); break;
    }
    o->hb |= p->hb_event;
    if (o->coll) {
        injury(p->injury, o->v_imp, x[8], &o->ps, &o->pf);
    } else {
        o->v_imp = o->ps = o->pf = 0.0;
    }
}

/* ---- variables from standard normals (SPEC 5) ------------------------------------------------------ */

static double line_z(const Params *p, double u)
{
    const double *t = p->line_table;
    if (!t) return u;
    double pos = (u + 9.0) * ((NLINE - 1) / 18.0);
    if (pos <= 0.0) return t[0];
    if (pos >= NLINE - 1) return t[NLINE - 1];
    int i = (int)pos;
    return t[i] + (pos - i) * (t[i + 1] - t[i]);
}

static double value(const Params *p, int i, double z)
{
    switch (p->vtype[i]) {
    case NORMAL: return p->p1[i] + p->p2[i] * z;
    case LOGNORMAL: return p->p1[i] * exp(p->p2[i] * z);
    case UNIFORM: return p->p1[i] + (p->p2[i] - p->p1[i]) * 0.5 * erfc(-z * M_SQRT1_2);
    default: return p->p1[i];
    }
}

static double clip(const Params *p, int i, double v) { return fmin(fmax(v, p->lo[i]), p->hi[i]); }

static int capped(const Params *p)
{
    return p->kernel == CROSSING || p->kernel == OBSTACLE || p->kernel == LATERAL;
}

/* variables 0..8 with factor multipliers, clip and speed policy */
static void head(const Params *p, const double *u, const uint8_t *F, const uint8_t *C, double *x)
{
    for (int i = 0; i < LINE; i++) {
        double z = 0.0;
        if (p->vtype[i] != CONSTV)
            for (int j = 0; j <= i; j++) z += p->chol[i][j] * u[j];
        x[i] = value(p, i, z);
    }
    for (int f = 0; f < NFAC; f++)
        if (F[f])
            for (int i = 0; i < LINE; i++) x[i] *= p->mult[f][i];
    for (int i = 0; i < LINE; i++) x[i] = clip(p, i, x[i]);
    if (capped(p)) {
        x[0] = fmin(x[0], p->cap);
        for (int f = 0; f < NFAC; f++)
            if (F[f] && C[f]) x[0] = fmin(x[0], p->cap_f[f]);
    }
}

/* factor on variable 9 from the speed, 1 if it does not apply */
static double speed_factor(const Params *p, double v0)
{
    if (p->beta == 0.0 || (p->kernel != CROSSING && p->kernel != OBSTACLE)) return 1.0;
    return pow(v0 / 10.0, p->beta);
}

/* base = value of variable 9 before multipliers; sf = speed_factor */
static double line_var(const Params *p, double base, const uint8_t *F, double sf)
{
    for (int f = 0; f < NFAC; f++)
        if (F[f]) base *= p->mult[f][LINE];
    base = clip(p, LINE, base);
    return sf == 1.0 ? base : clip(p, LINE, base * sf);
}

static void transform(const Params *p, const double *u, const uint8_t *F, const uint8_t *C, double *x)
{
    head(p, u, F, C, x);
    x[LINE] = line_var(p, value(p, LINE, line_z(p, u[LINE])), F, speed_factor(p, x[0]));
}

/* ---- random numbers: xoshiro256++ (Blackman & Vigna), seeded by splitmix64 -------------------------- */

typedef struct { uint64_t s[4]; } Rng;

static uint64_t splitmix64(uint64_t *x)
{
    uint64_t z = (*x += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

#define SALT_SAMPLE 0x73616d706c650000ULL    /* separates the streams of sample from those of run_mc */

/* one stream per (seed, block, salt). The hash is nested, state = h(h(seed) ^ block ^ salt), so it is not
 * symmetric in seed and block */
static void rng_seed(Rng *r, uint64_t seed, uint64_t block, uint64_t salt)
{
    uint64_t a = seed;
    uint64_t b = splitmix64(&a) ^ block ^ salt;
    uint64_t state = splitmix64(&b);
    for (int i = 0; i < 4; i++) r->s[i] = splitmix64(&state);
}

static inline uint64_t rotl(uint64_t x, int k) { return (x << k) | (x >> (64 - k)); }

/* uniform on [0, 1) */
static inline double unif(Rng *r)
{
    uint64_t *s = r->s;
    uint64_t out = rotl(s[0] + s[3], 23) + s[0], t = s[1] << 17;
    s[2] ^= s[0];
    s[3] ^= s[1];
    s[1] ^= s[2];
    s[0] ^= s[3];
    s[2] ^= t;
    s[3] = rotl(s[3], 45);
    return (double)(out >> 11) * 0x1.0p-53;
}

/* first generator state of a stream, for the tests */
void rx1_stream_state(uint64_t seed, uint64_t block, int is_sample, uint64_t *state)
{
    Rng r;
    rng_seed(&r, seed, block, is_sample ? SALT_SAMPLE : 0);
    for (int i = 0; i < 4; i++) state[i] = r.s[i];
}

/* one encounter: factors, recognition, then ten independent normals (Box-Muller) */
static void draw(const Params *p, Rng *r, double *u, uint8_t *F, uint8_t *C)
{
    for (int f = 0; f < NFAC; f++) {
        int par = p->parent[f];
        double prob = (par < 0 || F[par]) ? p->p_on[f] : p->p_off[f];
        F[f] = unif(r) < prob;
        C[f] = (unif(r) < p->p_cap[f]) & F[f];
    }
    for (int i = 0; i < NVAR; i += 2) {
        double rad = sqrt(-2.0 * log(1.0 - unif(r))), s, c;
        sincos(2.0 * M_PI * unif(r), &s, &c);
        u[i] = rad * c;
        u[i + 1] = rad * s;
    }
}

/* ---- threads ---------------------------------------------------------------------------------------- */

/* run work(arg) on `threads` threads, the calling one included; work takes its items from a shared counter,
 * so the threads that could be started finish the job even if others fail to start */
static void parallel(void *(*work)(void *), void *arg, int threads)
{
    pthread_t id[MAX_THREADS];
    int started = 0;
    while (started < threads - 1 && started < MAX_THREADS && !pthread_create(&id[started], NULL, work, arg))
        started++;
    work(arg);
    for (int i = 0; i < started; i++) pthread_join(id[i], NULL);
}

/* ---- Monte Carlo ------------------------------------------------------------------------------------ */

typedef struct {
    int64_t n_hb, n_coll;
    double sum_serious, sum_fatal, sum_serious2, sum_fatal2;
    int64_t k_serious, k_fatal;
    int64_t n_over;     /* runs with p above b: must stay 0 */
} Sums;

typedef struct {
    const Params *p;
    uint64_t seed;
    int64_t n, blocks, next;
    double b_s, b_f;
    Sums *out;
} McJob;

static void *mc_work(void *arg)
{
    McJob *job = arg;
    for (;;) {
        int64_t blk = __atomic_fetch_add(&job->next, 1, __ATOMIC_RELAXED);
        if (blk >= job->blocks) return NULL;
        int64_t left = job->n - blk * BLOCK;
        int m = left < BLOCK ? (int)left : BLOCK;
        Sums s = {0};
        Rng r;
        rng_seed(&r, job->seed, (uint64_t)blk, 0);
        for (int k = 0; k < m; k++) {
            double u[NVAR], x[NVAR];
            uint8_t F[NFAC], C[NFAC];
            Out o;
            draw(job->p, &r, u, F, C);
            double t_s = unif(&r), t_f = unif(&r);     /* always consumed: streams stay aligned */
            transform(job->p, u, F, C, x);
            eval_one(job->p, x, &o);
            s.n_hb += o.hb;
            s.n_coll += o.coll;
            s.sum_serious += o.ps;
            s.sum_fatal += o.pf;
            s.sum_serious2 += o.ps * o.ps;
            s.sum_fatal2 += o.pf * o.pf;
            s.k_serious += t_s * job->b_s < o.ps;      /* probability ps / b_s */
            s.k_fatal += t_f * job->b_f < o.pf;
            s.n_over += o.ps > job->b_s || o.pf > job->b_f;
        }
        job->out[blk] = s;
    }
}

/* returns 0, or 1 if memory is missing; sums are added in block order */
int rx1_run_mc(const Params *p, int64_t n, uint64_t seed, int threads, double b_s, double b_f, Sums *total)
{
    McJob job = { p, seed, n, (n + BLOCK - 1) / BLOCK, 0, b_s, b_f, NULL };
    job.out = calloc((size_t)job.blocks + 1, sizeof(Sums));
    if (!job.out) return 1;
    parallel(mc_work, &job, threads);
    Sums t = {0};
    for (int64_t i = 0; i < job.blocks; i++) {
        const Sums *s = &job.out[i];
        t.n_hb += s->n_hb;
        t.n_coll += s->n_coll;
        t.sum_serious += s->sum_serious;
        t.sum_fatal += s->sum_fatal;
        t.sum_serious2 += s->sum_serious2;
        t.sum_fatal2 += s->sum_fatal2;
        t.k_serious += s->k_serious;
        t.k_fatal += s->k_fatal;
        t.n_over += s->n_over;
    }
    free(job.out);
    *total = t;
    return 0;
}

/* Upper limits of p_serious and p_fatal over the clipped box [lo, hi].
 * Every curve rises with impact speed, and PED/CYC with age, so both are taken at their largest values.
 * Speed limits: K1 ego only brakes, so vz <= v0 <= hi0; v_act <= hi3 adds in quadrature.
 * K2 closing speed <= v - (v - a_e min(T_b, v/a_e)) <= min(v, a_e T_b).
 * K3 v_imp <= v0 - v_lead <= hi0 - lo2.  K4 v0 + v_other <= hi0 + hi4.
 * K5 vz <= a_s t_ov, and vz <= sqrt(2 a_s s0) in both branches.  Caps only lower x0 and are ignored.
 * The factor 1 + 1e-12 covers rounding in the kernel's own speed. */
void rx1_injury_sup(const Params *p, double *b_s, double *b_f)
{
    const double *hi = p->hi;
    double v;
    switch (p->kernel) {
    case CROSSING: v = hypot(hi[0], hi[3]); break;
    case REAR_END: v = fmin(hi[0], hi[2] * hi[3]); break;
    case OBSTACLE: v = fmax(hi[0] - p->lo[2], 0.0); break;
    case LATERAL: v = hi[0] + hi[4]; break;
    default: v = fmin(hi[1] * hi[LINE], sqrt(2.0 * hi[1] * hi[0])); break;
    }
    injury(p->injury, v * (1.0 + 1e-12), hi[8], b_s, b_f);
}

/* ---- array entry points ----------------------------------------------------------------------------- */

void rx1_eval_x(const Params *p, int64_t n, const double *X, double *g, uint8_t *hb, uint8_t *coll,
                double *v_imp, double *ps, double *pf)
{
    for (int64_t k = 0; k < n; k++) {
        Out o;
        eval_one(p, X + k * NVAR, &o);
        g[k] = o.g;
        hb[k] = o.hb;
        coll[k] = o.coll;
        v_imp[k] = o.v_imp;
        ps[k] = o.ps;
        pf[k] = o.pf;
    }
}

void rx1_transform(const Params *p, int64_t n, const double *U, const uint8_t *F, const uint8_t *C, double *X)
{
    for (int64_t k = 0; k < n; k++)
        transform(p, U + k * NVAR, F + k * NFAC, C + k * NFAC, X + k * NVAR);
}

void rx1_sample(const Params *p, int64_t n, uint64_t seed, double *U, uint8_t *F, uint8_t *C)
{
    Rng r;
    for (int64_t k = 0; k < n; k++) {
        if (k % BLOCK == 0) rng_seed(&r, seed, (uint64_t)(k / BLOCK), SALT_SAMPLE);
        draw(p, &r, U + k * NVAR, F + k * NFAC, C + k * NFAC);
    }
}

typedef struct {
    const Params *p;
    int64_t n, next;
    const double *U;
    const uint8_t *F, *C;
    int grid;
    const double *base, *w;     /* variable 9 before multipliers, and weight, per grid node */
    const double *offset;       /* NULL = the grid above; else shift of row i in grid steps, [0, 1) */
    double umax;
    double *hb, *coll, *ps, *pf;
} LineJob;

#define ROWS 64     /* rows taken at a time */

static void *line_work(void *arg)
{
    LineJob *job = arg;
    const Params *p = job->p;
    for (;;) {
        int64_t first = __atomic_fetch_add(&job->next, ROWS, __ATOMIC_RELAXED);
        if (first >= job->n) return NULL;
        int64_t end = first + ROWS < job->n ? first + ROWS : job->n;
        for (int64_t k = first; k < end; k++) {
            const uint8_t *F = job->F + k * NFAC;
            double x[NVAR], hb = 0.0, coll = 0.0, ps = 0.0, pf = 0.0;
            head(p, job->U + k * NVAR, F, job->C + k * NFAC, x);
            double sf = speed_factor(p, x[0]);
            /* Shifted rule: nodes -umax, -umax + (j + offset) h for j = 0..grid-2, and umax; trapezoid
             * over these cells (the two end cells are offset h and (1 - offset) h wide), weights
             * normalised to 1. Away from the ends every node has weight h phi(u), so the mean over a
             * uniform offset is the integral itself. */
            int shifted = job->offset != NULL;
            int nodes = job->grid + shifted;
            double umax = job->umax, h = 2.0 * umax / (job->grid - 1), total = 0.0;
            double first_u = shifted ? -umax + job->offset[k] * h : 0.0;
            for (int i = 0; i < nodes; i++) {
                Out o;
                double w, base;
                if (shifted) {
                    double u = i == 0 ? -umax : i == nodes - 1 ? umax : first_u + (i - 1) * h;
                    double left = i <= 1 ? -umax : first_u + (i - 2) * h;
                    double right = i >= nodes - 2 ? umax : first_u + i * h;
                    w = 0.5 * (right - left) * exp(-0.5 * u * u);
                    base = value(p, LINE, line_z(p, u));
                    total += w;
                } else {
                    w = job->w[i];
                    base = job->base[i];
                }
                x[LINE] = line_var(p, base, F, sf);
                eval_one(p, x, &o);
                hb += w * o.hb;
                coll += w * o.coll;
                ps += w * o.ps;
                pf += w * o.pf;
            }
            if (shifted) {
                hb /= total;
                coll /= total;
                ps /= total;
                pf /= total;
            }
            job->hb[k] = hb;
            job->coll[k] = coll;
            job->ps[k] = ps;
            job->pf[k] = pf;
        }
    }
}

/* returns 0, or 1 if memory is missing */
int rx1_line_integral(const Params *p, int64_t n, const double *U, const uint8_t *F, const uint8_t *C,
                      int grid, const double *u, const double *w, const double *offset, double umax, int threads,
                      double *hb, double *coll, double *ps, double *pf)
{
    double *base = malloc((size_t)grid * sizeof(double));
    if (!base) return 1;
    for (int i = 0; i < grid; i++) base[i] = value(p, LINE, line_z(p, u[i]));
    LineJob job = { p, n, 0, U, F, C, grid, base, w, offset, umax, hb, coll, ps, pf };
    parallel(line_work, &job, threads);
    free(base);
    return 0;
}
