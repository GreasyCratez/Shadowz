// DSP tests for src/shadow_engine.h and src/shadow_presets.h (no plugin framework). Build: python tools/run_tests.py
// (or tools/build_all.py).
//
// Measures the core effect (sub-octave intervals in cents, polyphony, WARP intervals, delay times free and synced,
// MULTI tap positions, the envelope filter and the input gate, feedback stability), checks bypass and Bend Off
// bit-exactness, mono compatibility and the preset logic, level-matches Init against bypass, renders every factory
// program and stresses every mode with random parameters.
#include "shadow_presets.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <vector>

using namespace shd;
using shp::kDef;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float FS = 48000.0f;
static const int B = 128;

struct Run
{
    Engine e;
    std::vector<float> L, R, in;
    Run() { e.prepare(FS); }
    void feed(int n, const std::function<float(int)>& f, const std::function<Settings(int)>& g)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f); in.assign((size_t)n, 0.0f);
        std::vector<float> a(B), oa(B), ob(B);
        for (int i = 0; i < n; i += B)
        {
            const int m = std::min(B, n - i);
            for (int k = 0; k < m; ++k) { a[k] = f(i + k); in[(size_t)(i + k)] = a[k]; }
            e.set(g(i));
            e.process(a.data(), a.data(), oa.data(), ob.data(), m);
            for (int k = 0; k < m; ++k) { L[(size_t)(i + k)] = oa[k]; R[(size_t)(i + k)] = ob[k]; }
        }
    }
    void feed(int n, const std::function<float(int)>& f, const Settings& s) { feed(n, f, [&](int) { return s; }); }
    std::vector<float> wet(int ch = 0) const    // output minus the dry input (level 64 = unity)
    {
        std::vector<float> w(L.size());
        for (size_t i = 0; i < w.size(); ++i) w[i] = (ch == 0 ? L[i] : R[i]) - in[i];
        return w;
    }
    float rms(const std::vector<float>& x, int from, int to) const
    {
        double s = 0; int c = 0;
        for (int i = from; i < to && i < (int)x.size(); ++i) { s += (double)x[(size_t)i] * x[(size_t)i]; ++c; }
        return (float)std::sqrt(s / std::max(1, c));
    }
    float peak() const { float p = 0; for (size_t i = 0; i < L.size(); ++i) p = std::max(p, std::max(std::fabs(L[i]), std::fabs(R[i]))); return p; }
    bool finite(float lim) const
    {
        for (size_t i = 0; i < L.size(); ++i)
            if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > lim || std::fabs(R[i]) > lim) return false;
        return true;
    }
};

static Settings base()
{
    Settings s = shp::toSettings(kDef);
    s.width = 0;
    return s;
}

static std::function<float(int)> sine(float hz, float amp) { return [=](int i) { return amp * std::sin(2.0f * kPi * hz * (float)i / FS); }; }
static float noiseAt(int i) { uint32_t x = (uint32_t)i * 2654435761u; x ^= x >> 15; x *= 2246822519u; x ^= x >> 13; return (float)(x & 0xFFFF) / 32768.0f - 1.0f; }
static std::function<float(int)> pluck(float amp = 0.45f)
{
    return [=](int i) {
        static const float notes[4] = { 110.0f, 146.83f, 196.0f, 130.81f };
        const int per = (int)FS / 2;
        const int n = i / per;
        const float t = (float)(i % per) / FS;
        const float f = notes[n & 3];
        float ph = std::fmod(f * t, 1.0f);
        return amp * (2.0f * ph - 1.0f) * std::exp(-t * 5.0f);
    };
}

// Hann-windowed Goertzel-style magnitude at f over x[a, b)
static double mag(const std::vector<float>& x, int a, int b, double f)
{
    double re = 0, im = 0;
    const int n = b - a;
    for (int i = 0; i < n; ++i)
    {
        const double w = 0.5 - 0.5 * std::cos(6.2831853071795 * i / n);
        const double ph = 6.2831853071795 * f * (a + i) / FS;
        re += w * x[(size_t)(a + i)] * std::cos(ph); im -= w * x[(size_t)(a + i)] * std::sin(ph);
    }
    return 2.0 * std::sqrt(re * re + im * im) / n * 2.0;
}
static double peakFreq(const std::vector<float>& x, int a, int b, double f0, double f1, double step, double* m = nullptr)
{
    double best = 0, bf = f0;
    for (double f = f0; f <= f1; f += step) { const double v = mag(x, a, b, f); if (v > best) { best = v; bf = f; } }
    if (m) *m = best;
    return bf;
}
static double cents(double f, double ref) { return 1200.0 * std::log2(f / ref); }
static double dbOf(double x) { return 20.0 * std::log10(x + 1e-12); }

static bool same(const Run& a, const Run& b)
{
    for (size_t i = 0; i < a.L.size(); ++i) if (a.L[i] != b.L[i] || a.R[i] != b.R[i]) return false;
    return true;
}

int main()
{
    std::printf("== Shadowz DSP tests (fs %.0f)\n", FS);

    // ---- 1. SUB: the polyphonic sub octaves, in cents ---------------------------------------------------------------
    // (The shifters' grains are pitch-synchronous, so the sub holds on every note; 1b sweeps E2..E6.)
    {
        Settings s = base(); s.mode = kSub; s.span = 0; s.filter = 0; s.time = 40;
        Run r; r.feed((int)(3 * FS), sine(200.0f, 0.3f), s);
        const std::vector<float> w = r.wet();
        double m = 0; const double f = peakFreq(w, (int)FS, (int)(3 * FS), 90.0, 110.0, 0.02, &m);
        std::printf("-- SUB, sine 200 Hz, Span 0: sub peak %.3f Hz = %+.2f cents from 100 Hz (level %.1f dBFS)\n", f, cents(f, 100.0), dbOf(m));
        CHECK(std::fabs(cents(f, 100.0)) < 3.0 && m > 0.02, "sub octave off (%.2f cents, %.3f)", cents(f, 100.0), m);

        Settings s2 = s; s2.span = 127;
        Run r2; r2.feed((int)(3 * FS), sine(200.0f, 0.3f), s2);
        const std::vector<float> w2 = r2.wet();
        double m2 = 0; const double f2 = peakFreq(w2, (int)FS, (int)(3 * FS), 45.0, 55.0, 0.02, &m2);
        std::printf("   Span 127: second sub peak %.3f Hz = %+.2f cents from 50 Hz (level %.1f dBFS)\n", f2, cents(f2, 50.0), dbOf(m2));
        CHECK(std::fabs(cents(f2, 50.0)) < 4.0 && m2 > 0.01, "two-octave sub off (%.2f cents)", cents(f2, 50.0));

        // polyphony: 200 + 600 Hz -> 100 + 300 Hz, with no 150 Hz mixture tone
        auto two = [](int i) { return 0.2f * std::sin(2.0f * kPi * 200.0f * (float)i / FS) + 0.2f * std::sin(2.0f * kPi * 600.0f * (float)i / FS); };
        Run r3; r3.feed((int)(3 * FS), two, s);
        const std::vector<float> w3 = r3.wet();
        double ma = 0, mb = 0;
        const double fa = peakFreq(w3, (int)FS, (int)(3 * FS), 90.0, 110.0, 0.02, &ma), fb = peakFreq(w3, (int)FS, (int)(3 * FS), 290.0, 310.0, 0.02, &mb);
        const double mid = mag(w3, (int)FS, (int)(3 * FS), 150.0);
        std::printf("-- polyphony, 200 + 600 Hz: sub peaks %.2f / %.2f Hz (%+.1f / %+.1f cents), 150 Hz mixture tone %.1f dB below\n",
                    fa, fb, cents(fa, 100.0), cents(fb, 300.0), dbOf(ma) - dbOf(mid));
        CHECK(std::fabs(cents(fa, 100.0)) < 4.0 && std::fabs(cents(fb, 300.0)) < 4.0, "polyphonic subs off");
        CHECK(dbOf(ma) - dbOf(mid) > 20.0, "intermodulation tone too strong");
    }


    // ---- 1b. SUB level across notes: the sub must not drop out on any note E2..E6 (every semitone, sine and saw) -------
    {
        for (int kind = 0; kind < 2; ++kind)
        {
            Settings s = base(); s.mode = kSub; s.span = 0; s.filter = 0; s.time = 40;
            std::vector<double> lv;
            for (int n = 0; n < 49; ++n)
            {
                const float f0 = 82.407f * std::pow(2.0f, (float)n / 12.0f);
                const std::function<float(int)> src = kind == 0 ? sine(f0, 0.3f) : std::function<float(int)>([=](int i) {
                    return 0.3f * (2.0f * std::fmod(f0 * (float)i / FS, 1.0f) - 1.0f); });
                Run r; r.feed((int)(4 * FS), src, s);
                const std::vector<float> w = r.wet();
                double m = 0; peakFreq(w, (int)(3 * FS), (int)(4 * FS), f0 * 0.5 * 0.99, f0 * 0.5 * 1.01, f0 * 0.5 * 0.001, &m);
                lv.push_back(dbOf(m));
            }
            double mean = 0, mn = 1e9, mx = -1e9;
            for (double v : lv) { mean += v; mn = std::min(mn, v); mx = std::max(mx, v); }
            mean /= (double)lv.size();
            std::printf("-- SUB level E2..E6, %s: mean %.1f dB, min %+.1f, max %+.1f dB re mean\n", kind ? "saw" : "sine", mean, mn - mean, mx - mean);
            CHECK(mn - mean > -6.0, "sub drops %.1f dB below the mean on some note", mn - mean);
        }
    }


    // ---- 2. WARP: the climbing and falling intervals ----------------------------------------------------------------------
    {
        const float tp = 72.6f;                                       // Time ~ 250 ms
        const float Tsec = timeMsFree(tp) / 1000.0f;
        for (float span : { 0.0f, 64.0f, 127.0f })
        {
            Settings s = base(); s.mode = kWarp; s.time = tp; s.span = span; s.filter = 127;
            const float st = warpSemis(span);
            const int bl = (int)(0.3 * FS);
            Run r; r.feed((int)(2 * FS), [&](int i) { return i < bl ? 0.3f * (0.5f - 0.5f * std::cos(6.2831853f * i / bl)) * std::sin(2.0f * kPi * 400.0f * (float)i / FS) : 0.0f; }, s);
            const std::vector<float> w = r.wet();
            const int a = (int)((0.15 + Tsec - 0.09) * FS), b = (int)((0.15 + Tsec + 0.09) * FS);
            const double eu = 400.0 * std::pow(2.0, st / 12.0), ed = 400.0 * std::pow(2.0, -st / 12.0);
            double mu = 0, md = 0;
            const double fu = peakFreq(w, a, b, eu * 0.97, eu * 1.03, 0.1, &mu), fd = peakFreq(w, a, b, ed * 0.97, ed * 1.03, 0.05, &md);
            std::printf("-- WARP Span %3.0f (%.1f semitones), first repeat of 400 Hz: up %.1f Hz = %+.1f cents, down %.1f Hz = %+.1f cents (%.0f / %.0f dBFS)\n",
                        span, st, fu, cents(fu, eu), fd, cents(fd, ed), dbOf(mu), dbOf(md));
            CHECK(std::fabs(cents(fu, eu)) < 12.0 && std::fabs(cents(fd, ed)) < 12.0, "WARP interval off at Span %.0f", span);
            CHECK(mu > 0.01 && md > 0.01, "WARP voices missing");
        }
        // repeats keep climbing / falling: the second repeat of the burst sits at twice the interval (Span 127: +-12 -> +-24 st)
        Settings s = base(); s.mode = kWarp; s.time = tp; s.span = 127; s.filter = 127;
        const int bl = (int)(0.3 * FS);
        Run r; r.feed((int)(2 * FS), [&](int i) { return i < bl ? 0.3f * (0.5f - 0.5f * std::cos(6.2831853f * i / bl)) * std::sin(2.0f * kPi * 800.0f * (float)i / FS) : 0.0f; }, s);
        const std::vector<float> w = r.wet();
        const int a = (int)((0.15 + 2 * Tsec - 0.08) * FS), b = (int)((0.15 + 2 * Tsec + 0.08) * FS);
        double m2 = 0; const double f2 = peakFreq(w, a, b, 190.0, 210.0, 0.05, &m2);     // 800 Hz down two octaves = 200 Hz
        std::printf("   second repeat of 800 Hz at Span 127: down-down voice %.2f Hz = %+.1f cents from 200 Hz (%.0f dBFS)\n", f2, cents(f2, 200.0), dbOf(m2));
        CHECK(std::fabs(cents(f2, 200.0)) < 20.0 && m2 > 0.003, "the repeats do not keep falling");
    }

    // ---- 3. delay times: MULTI's main tap, free and synced; the tap positions --------------------------------------------------
    {
        auto echoAt = [&](Settings s, double lo, double hi) {         // time (ms) of the largest wet peak between lo and hi ms
            Run r; r.feed((int)(3.2 * FS), [](int i) { return i == 1000 ? 0.5f : 0.0f; }, s);
            const std::vector<float> w = r.wet();
            double best = 0; int bi = 0;
            for (int i = 1000 + (int)(lo * FS / 1000.0); i < 1000 + (int)(hi * FS / 1000.0) && i < (int)w.size(); ++i)
                if (std::fabs(w[(size_t)i]) > best) { best = std::fabs(w[(size_t)i]); bi = i; }
            return (bi - 1000) * 1000.0 / FS;
        };
        for (float t : { 0.0f, 40.0f, 64.0f, 100.0f, 127.0f })
        {
            Settings s = base(); s.mode = kMulti; s.span = 0; s.filter = 0; s.time = t;
            const double want = timeMsFree(t);
            const double got = echoAt(s, want - 12.0, want + 12.0);
            std::printf("-- MULTI free Time %3.0f: main tap at %.1f ms (the map says %.1f ms)\n", t, got, want);
            CHECK(std::fabs(got - want) < 3.0, "free delay time off at Time %.0f", t);
        }
        for (int di = 0; di < kNumDiv; ++di)
        {
            Settings s = base(); s.mode = kMulti; s.span = 0; s.filter = 0; s.sync = true; s.bpm = 120.0;
            s.time = (float)(((double)di + 0.5) / kNumDiv * 127.0);
            const double want = kDivBeats[di] * 500.0;
            const double got = echoAt(s, want - 12.0, want + 12.0);
            std::printf("   synced %-5s at 120 bpm: %.1f ms (expected %.1f ms)\n", divName(di), got, want);
            CHECK(std::fabs(got - want) < 3.0, "synced delay time off for %s", divName(di));
        }
        Settings s = base(); s.mode = kMulti; s.span = 127; s.filter = 0; s.time = 70;
        const double T = timeMsFree(70);
        Run r; r.feed((int)(2.0 * FS), [](int i) { return i == 1000 ? 0.5f : 0.0f; }, s);
        const std::vector<float> w = r.wet();
        std::printf("-- MULTI Span 127, Time 70 (%.0f ms): taps at", T);
        for (double fr : { 0.25, 0.5, 0.75, 1.0 })
        {
            double best = 0; int bi = 0;
            for (int i = 1000 + (int)((fr * T - 6.0) * FS / 1000.0); i < 1000 + (int)((fr * T + 6.0) * FS / 1000.0); ++i)
                if (std::fabs(w[(size_t)i]) > best) { best = std::fabs(w[(size_t)i]); bi = i; }
            const double ms = (bi - 1000) * 1000.0 / FS;
            std::printf(" %.1f ms (%.3f)", ms, best);
            CHECK(std::fabs(ms - fr * T) < 3.0 && best > 0.01, "tap at %.2f T missing", fr);
        }
        std::printf("\n");
    }

    // ---- 4. the envelope filter, the input gate, the MULTI filter -----------------------------------------------------------
    {
        std::printf("-- SUB filter cutoff (quiet / loud input) at Filter 0 / 64 / 127:");
        double prevLoud = 0;
        for (float f : { 0.0f, 64.0f, 127.0f })
        {
            double hz[2];
            int k = 0;
            for (float amp : { 1e-4f, 0.5f })
            {
                Settings s = base(); s.mode = kSub; s.filter = f;
                Run r; r.feed((int)(1.0 * FS), [&](int i) { return amp * noiseAt(i); }, s);
                hz[k++] = r.e.filterHz();
            }
            std::printf("  %.0f / %.0f Hz", hz[0], hz[1]);
            if (f == 0) CHECK(std::fabs(hz[0] - 1200.0) < 20.0 && std::fabs(hz[1] - 1200.0) < 20.0, "Filter 0 should be a fixed 1.2 kHz");
            if (f == 127) CHECK(hz[0] < 400.0 && hz[1] > 8000.0, "Filter 127 should sweep 300 Hz .. 9 kHz with the envelope");
            CHECK(hz[1] >= prevLoud, "loud cutoff must rise with Filter");
            prevLoud = hz[1];
        }
        std::printf("\n");
        // the input gate: a quiet signal does not enter the delay at high Filter
        auto wetRms = [&](float f, float amp) {
            Settings s = base(); s.mode = kSub; s.filter = f; s.span = 40;
            Run r; r.feed((int)(2 * FS), sine(220.0f, amp), s);
            return r.rms(r.wet(), (int)FS, (int)(2 * FS));
        };
        const float q0 = wetRms(0, 0.005f), q1 = wetRms(120, 0.005f), l0 = wetRms(0, 0.3f), l1 = wetRms(120, 0.3f);
        std::printf("-- input gate (threshold %.0f dB at Filter 120): quiet input wet %.2e (Filter 0) -> %.2e (120); loud %.3f -> %.3f\n",
                    gateThresholdDb(120.0f), q0, q1, l0, l1);
        CHECK(q1 < 0.05f * q0, "the gate should close on a quiet input at high Filter");
        CHECK(l1 > 0.3f * l0, "the gate should open on a loud input");
        // MULTI filter: high band energy of noise
        auto band = [&](float f) {
            Settings s = base(); s.mode = kMulti; s.span = 0; s.filter = f; s.time = 20;
            Run r; r.feed((int)(2 * FS), [](int i) { return 0.2f * noiseAt(i); }, s);
            const std::vector<float> w = r.wet();
            double hi = 0, lo = 0;
            for (double fr = 3000; fr < 6000; fr += 150) hi += mag(w, (int)FS, (int)(2 * FS), fr);
            for (double fr = 100; fr < 400; fr += 15) lo += mag(w, (int)FS, (int)(2 * FS), fr);
            return dbOf(hi / 20.0) - dbOf(lo / 20.0);
        };
        const double b0 = band(0), b1 = band(127);
        std::printf("-- MULTI filter: 3-6 kHz relative to 100-400 Hz: %.1f dB at Filter 0 (10 kHz), %.1f dB at Filter 127 (400 Hz); comb %.2f .. %.2f ms\n",
                    b0, b1, multiCombMs(0), multiCombMs(127));
        CHECK(b0 - b1 > 15.0, "MULTI Filter should darken the repeats");
    }

    // ---- 5. bypass, mono compatibility, Bend Off, mode switching --------------------------------------------------------------
    {
        Settings s = shp::toSettings(kDef); s.engage = false;
        Run b; b.feed((int)(2 * FS), pluck(), s);
        bool ok = true; for (int i = 0; i < (int)(2 * FS); ++i) { const float x = pluck()(i); if (b.L[i] != x || b.R[i] != x) ok = false; }
        CHECK(ok, "bypass must be bit-exact dry");
        for (int mode = 0; mode < 3; ++mode)
        {
            s = shp::toSettings(kDef); s.width = 0; s.mode = mode;
            Run m; m.feed((int)(6 * FS), pluck(), s);
            ok = true; for (size_t i = 0; i < m.L.size(); ++i) if (m.L[i] != m.R[i]) ok = false;
            CHECK(ok, "Width 0 with a mono input must give identical channels (mode %d)", mode);
        }
        s = shp::toSettings(kDef); s.mode = kMulti; s.width = 127;
        Run w; w.feed((int)(6 * FS), pluck(), s);
        bool diff = false; for (size_t i = 0; i < w.L.size(); ++i) if (w.L[i] != w.R[i]) diff = true;
        CHECK(diff, "Width 127 must decorrelate the MULTI channels");
        std::printf("-- bypass bit-exact, Width 0 mono-identical in every mode, Width 127 spreads MULTI: %s\n", fails ? "see FAIL" : "ok");

        for (int mode = 0; mode < 3; ++mode)
        {
            Settings st = shp::toSettings(kDef); st.mode = mode; Settings off = st;
            off.bend = false; off.bUmbra = 90; off.bPenumbra = 90; off.bDusk = 90; off.bFlare = 90; off.bGnomon = 90; off.bZenith = 90; off.bHours = 2;
            Run r1, r2, r3;
            r1.feed((int)(8 * FS), pluck(), st);
            r2.feed((int)(8 * FS), pluck(), off);
            CHECK(same(r1, r2), "Bend Off must be bit-identical whatever the bend knobs say (mode %d)", mode);
            Settings on0 = st; on0.bend = true;
            r3.feed((int)(8 * FS), pluck(), on0);
            CHECK(same(r1, r3), "Bend on with every bend at zero must equal the stock sound (mode %d)", mode);
        }
        std::printf("-- Bend Off bit-identical in every mode (all bends 70 %%, Hours Crawl), Bend on at zero identical: %s\n", fails ? "see FAIL" : "ok");

        // clicks: a mode switch every 0.5 s, engage toggles, knob jumps, on a 220 Hz sine. SUB's fuzz is a hard-clipped
        // copy (steep edges by design), so the yardstick is each mode's own steady-state largest 2nd difference.
        auto maxD2 = [&](const Run& r) { double mx = 0; for (size_t i = 2; i < r.L.size(); ++i) mx = std::max(mx, (double)std::fabs(r.L[i] - 2.0f * r.L[i - 1] + r.L[i - 2])); return mx; };
        double steady = 0;
        for (int mode = 0; mode < 3; ++mode)
        {
            Settings q = shp::toSettings(kDef); q.mode = mode;
            Run st; st.feed((int)(4 * FS), sine(220.0f, 0.5f), q);
            steady = std::max(steady, maxD2(st));
        }
        const int n = (int)(8 * FS);
        Settings a = shp::toSettings(kDef);
        Run r;
        r.feed(n, sine(220.0f, 0.5f), [&](int i) {
            Settings q = a; const int k = (int)(i / (0.5 * FS));
            q.mode = k % 3; q.engage = (k % 5) != 3; q.span = (float)((k * 53) % 128); q.filter = (float)((k * 29) % 128);
            return q;
        });
        const double mx = maxD2(r);
        std::printf("-- mode switches / engage / Span / Filter jumps on a 220 Hz sine (Time sweeps glide like tape by design: 90 ms): largest 2nd difference %.4f (steady state of the loudest mode %.4f)\n", mx, steady);
        // (a mode switch drops the old repeats, so the new mode's first echo starts from silence mid-wave: a delay's own
        // onset, not a click; the bound is "nothing like a full-scale step")
        CHECK(mx < 0.15, "step on a mode switch or a jump (%.4f vs %.4f)", mx, steady);
        for (int mode = 0; mode < 3; ++mode)
        {
            Run rj;
            rj.feed(n, sine(220.0f, 0.5f), [&](int i) {
                Settings q = a; const int k = (int)(i / (0.5 * FS));
                q.mode = mode; q.engage = (k % 5) != 3; q.span = (float)((k * 53) % 128); q.filter = (float)((k * 29) % 128);
                return q;
            });
            const double mj = maxD2(rj);
            std::printf("   jumps of Span / Filter / Engage within mode %d: largest 2nd difference %.4f\n", mode, mj);
            CHECK(mj < 3.0 * steady + 0.02, "click on a knob jump in mode %d (%.4f vs %.4f)", mode, mj, steady);
        }
    }

    // ---- 6. feedback stability: Span 127 in every mode, then silence --------------------------------------------------------
    {
        for (int mode = 0; mode < 3; ++mode)
        {
            Settings s = shp::toSettings(kDef); s.mode = mode; s.span = 127; s.time = 40; s.filter = 100;
            Run r; r.feed((int)(14 * FS), [](int i) { return i < 4800 ? 0.6f * noiseAt(i) : 0.0f; }, s);
            const double tail = r.rms(r.wet(), (int)(12 * FS), (int)(14 * FS));
            std::printf("-- Span 100 %%, mode %d: wet tail rms %.2e after 12 s of silence (peak %.2f)\n", mode, tail, r.peak());
            CHECK(r.finite(4.0f), "mode %d not bounded", mode);
            CHECK(tail < 1e-3, "mode %d feedback tail must die away (%.2e)", mode, tail);
        }
        for (int mode = 0; mode < 3; ++mode)
        {
            Settings s = shp::toSettings(kDef); s.mode = mode; s.span = 127; s.bend = true; s.bGnomon = 127; s.bFlare = 127; s.bUmbra = 127; s.bZenith = 127;
            Run r; r.feed((int)(20 * FS), pluck(0.9f), s);
            std::printf("   Gnomon 100 %% + Flare + Umbra + Zenith, mode %d: peak %.2f\n", mode, r.peak());
            CHECK(r.finite(6.0f), "bends must stay finite and bounded (mode %d)", mode);
        }
    }

    // ---- 7. preset logic: slots, hold, edit, save -----------------------------------------------------------------------------
    {
        shp::PresetLogic pl;
        float norm[4] = { 0.5f, 0.4f, 0.6f, 0.0f }, plain[4] = { 64.0f, 51.0f, 76.0f, 0.0f };
        pl.update(norm, plain, 0.0f, false, 0);
        CHECK(pl.eff[0] == 64.0f && pl.eff[2] == 76.0f, "live: the knobs play");
        pl.update(norm, plain, 0.0f, true, 1);     // PRESET, slot 2
        CHECK(pl.eff[0] == shp::kSlotInit[1].time && pl.eff[3] == 1.0f, "PRESET plays the slot (%.0f, %.0f)", pl.eff[0], pl.eff[3]);
        norm[1] = 0.9f; plain[1] = 114.0f;         // move SPAN: only SPAN is taken over
        pl.update(norm, plain, 0.0f, true, 1);
        CHECK(pl.eff[1] == 114.0f && pl.eff[0] == shp::kSlotInit[1].time, "moving one control releases only that control");
        pl.update(norm, plain, 1.0f, true, 1);     // SAVE writes what plays now into slot 2
        CHECK(pl.slot[1][1].load() == 114.0f && pl.slot[1][0].load() == shp::kSlotInit[1].time, "SAVE stores the playing values");
        pl.update(norm, plain, 1.0f, true, 3);     // turn the rotary to 4
        CHECK(pl.eff[1] == shp::kSlotInit[3].span, "turning the rotary in PRESET mode recalls the new slot");
        pl.update(norm, plain, 1.0f, false, 3);    // back to LIVE
        CHECK(pl.eff[1] == plain[1] && pl.eff[3] == plain[3], "LIVE hands the controls back");
        std::printf("-- preset logic (recall, edit-over-slot, save, rotary, live): %s\n", fails ? "see FAIL" : "ok");
    }

    // ---- 8. level match: Init against bypass on a plucked saw -------------------------------------------------------------------
    {
        Settings s = shp::toSettings(kDef);
        const int n = (int)(16 * FS);
        double d = 0;
        for (int i = (int)FS; i < n; ++i) d += (double)pluck()(i) * pluck()(i);
        for (int mode = 0; mode < 3; ++mode)
        {
            Settings t = s; t.mode = mode;
            Run r; r.feed(n, pluck(), t);
            double e = 0;
            for (int i = (int)FS; i < n; ++i) e += (double)r.L[i] * r.L[i];
            const double db = 10.0 * std::log10(e / d);
            std::printf("-- level vs bypass on a plucked saw, mode %d at the default knobs: %+.2f dB%s\n", mode, db, mode == 0 ? " (Init; window +-1 dB)" : "");
            if (mode == 0) CHECK(std::fabs(db) <= 1.0, "Init is not level-matched (%+.2f dB)", db);
            CHECK(std::fabs(db) <= 2.5, "mode %d too far from unity (%+.2f dB)", mode, db);
        }
    }

    // ---- 9. every program, and a stress with random parameters --------------------------------------------------------------------
    {
        int idx = 0;
        for (const shp::ProgDef& pd : shp::programs())
        {
            float v[shp::kNumParams];
            for (int i = 0; i < shp::kNumParams; ++i) v[i] = kDef[i];
            for (const shp::KV& x : pd.kv) v[x.p] = x.v;
            Settings s = shp::toSettings(v);
            s.bpm = s.sync ? 120.0 : 0.0;
            Run r; r.feed((int)(8 * FS), pluck(0.5f), s);
            const float rm = r.rms(r.L, (int)FS, (int)(8 * FS));
            const float wm = r.rms(r.wet(), (int)FS, (int)(8 * FS));
            std::printf("   program %2d %-20s rms %.3f wet %.3f peak %.3f\n", idx, pd.name, rm, wm, r.peak());
            CHECK(r.finite(1.0f), "program %s not finite / over full scale", pd.name);
            CHECK(rm > 0.01f && wm > 0.003f, "program %s is silent", pd.name);
            ++idx;
        }
        uint32_t rs = 12345;
        auto rnd = [&]() { rs ^= rs << 13; rs ^= rs >> 17; rs ^= rs << 5; return (float)(rs >> 8) / 16777216.0f; };
        int runs = 0;
        for (int bend = 0; bend < 2; ++bend)
            for (int mode = 0; mode < 3; ++mode)
                for (int hrs = 0; hrs < 3; ++hrs)
                {
                    Settings s = shp::toSettings(kDef);
                    Run r;
                    r.feed((int)(25 * FS), [&](int i) { return 0.6f * noiseAt(i) * (((i / 12000) % 3) ? 1.0f : 0.05f); }, [&](int i) {
                        if (i % (B * 5) == 0)
                        {
                            s.time = rnd() * 127; s.span = rnd() * 127; s.filter = rnd() * 127; s.width = rnd() * 127; s.level = rnd() * 127;
                            s.engage = rnd() > 0.15f; s.sync = rnd() > 0.5f; s.bpm = rnd() > 0.5f ? 60.0 + 180.0 * rnd() : 0.0;
                            s.bend = bend; s.bHours = hrs;
                            s.mode = rnd() > 0.7f ? (int)(rnd() * 2.99f) : mode;
                            s.bUmbra = rnd() * 127; s.bPenumbra = rnd() * 127; s.bDusk = rnd() * 127; s.bFlare = rnd() * 127;
                            s.bGnomon = rnd() * 127; s.bZenith = rnd() * 127;
                        }
                        return s;
                    });
                    CHECK(r.finite(30.0f), "stress run bend %d mode %d hours %d not finite", bend, mode, hrs);
                    ++runs;
                }
        std::printf("-- %d random-parameter stress runs of 25 s (bend off/on x mode x hours, random mode switches): done\n", runs);
    }

    // ---- 10. CPU -----------------------------------------------------------------------------------------------------------------
    {
        for (int mode = 0; mode < 3; ++mode)
        {
            Settings s = shp::toSettings(kDef); s.mode = mode; s.bend = true; s.bUmbra = 60; s.bPenumbra = 60; s.bDusk = 60; s.bFlare = 60; s.bGnomon = 60; s.bZenith = 60;
            Engine e; e.prepare(FS); e.set(s);
            std::vector<float> in(B), oa(B), ob(B);
            for (int k = 0; k < B; ++k) in[k] = 0.3f * noiseAt(k);
            const int blocks = (int)(60.0 * FS / B);
            const auto t0 = std::chrono::steady_clock::now();
            float sink = 0;
            for (int b = 0; b < blocks; ++b) { e.process(in.data(), in.data(), oa.data(), ob.data(), B); sink += oa[0]; }
            const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            std::printf("-- CPU, mode %d: 60 s of stereo audio (all bends on) in %.3f s = %.2f %% of one PC core (%.0fx real time) [%g]\n", mode, sec, sec / 60.0 * 100.0, 60.0 / sec, (double)sink * 0.0);
        }
        std::printf("-- memory: %d floats of delay line + %d input ring = %.0f KB per instance\n", kMaxDelay, kInLen, (kMaxDelay + kInLen + 4.0 * kCombLen) * 4 / 1024.0);
    }

    std::printf(fails ? "\n%d FAILURES\n" : "\nALL PASS\n", fails);
    return fails ? 1 : 0;
}
