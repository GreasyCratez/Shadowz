// shadow_engine.h - Shadowz DSP: a three-mode subharmonic multi-delay, modelled on the block diagram the Time Shadows II
// manual gives (TIME / SPAN / FILTER, a three-way mode switch).
//
// SPDX-License-Identifier: MIT
//
// Signal flow. The input is summed to mono (the real pedal is mono; our dry path stays stereo, the wet path is mono
// except in MULTI, where WIDTH pans the taps). The wet signal is added to the untouched dry signal, then LEVEL, then the
// footswitch (the wet part fades, the dry path never changes).
//
//   SUB    (left position)   in -> digital distortion (hard clip, 10-bit) + polyphonic sub octave (-12 st) and, with SPAN
//                            high, a second one at -24 st -> input gate (FILTER sets the threshold) -> delay line (TIME,
//                            SPAN = feedback) -> resonant low-pass whose cutoff follows the input's envelope (FILTER =
//                            how far) -> wet; the filtered repeat is what feeds back.
//   WARP   (middle)          in -> delay line; the read tap is two windowed pitch shifters in parallel, one up and one
//                            down by the same interval (3..12 semitones with SPAN), summed and fed back: every repeat
//                            climbs and falls further. FILTER = wet level (the manual: "in the middle position this
//                            controls the mix").
//   MULTI  (right position)  in -> delay line with four taps (T/4, T/2, 3T/4, T; SPAN brings the earlier taps in and
//                            raises the feedback) -> resonant low-pass (FILTER = cutoff, 10 kHz down to 400 Hz) -> a
//                            pole-zero comb whose delay moves with FILTER too (0.35 .. 5.6 ms): the "shift point of a
//                            phased delay line for pole-zero interpolation".
//   The sub octaves and the up/down voices are two-tap overlap-add delay-line pitch shifters (Hann windows that sum to
//   one), so they are polyphonic and clean on any input.
//
// BENT: six bends + a clock switch, all gated by the Bend master. They use their own generators and shifter instances,
// so the stock path is bit-identical while Bend is Off (and with Bend on and every bend at zero).
//
// Realtime: nothing is allocated in process(); buffers are sized in the constructor. Control work every 16 samples
// (a few pow, tan).

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace shd {

constexpr float kPi = 3.14159265358979f;
constexpr int kMaxDelay = 131072;     // 2.73 s at 48 kHz (power of two)
constexpr int kInLen = 8192;          // the input ring the sub / up shifters read
constexpr int kCombLen = 1024;
constexpr int kBlk = 16;
constexpr int kNumDiv = 8;
constexpr float kDivBeats[kNumDiv] = { 0.25f, 0.5f, 0.75f, 1.0f, 1.5f, 2.0f, 3.0f, 4.0f };
inline const char* divName(int i) { static const char* n[kNumDiv] = { "1/16", "1/8", "1/8.", "1/4", "1/4.", "1/2", "1/2.", "1 bar" }; return n[i]; }

inline float clamp127(float v) { return v < 0.0f ? 0.0f : (v > 127.0f ? 127.0f : v); }
inline float levelGain(float v) { v = clamp127(v); return v <= 64.0f ? std::pow(v / 64.0f, 1.6f) : 1.0f + (v - 64.0f) / 63.0f; }
inline int divIndex(float t) { return std::min(kNumDiv - 1, (int)(clamp127(t) / 127.0f * kNumDiv)); }
// --- parameter maps (shared by the plugin's value text and the tests) --------------------------------------------------
inline float timeMsFree(float t) { return 25.0f * std::pow(56.0f, clamp127(t) / 127.0f); }          // 25 ms .. 1.4 s
inline float warpSemis(float span) { return 3.0f + 9.0f * clamp127(span) / 127.0f; }                  // WARP interval
inline float multiCutHz(float f) { return 10000.0f * std::pow(0.04f, clamp127(f) / 127.0f); }        // MULTI cutoff
inline float multiCombMs(float f) { return 0.35f * std::pow(16.0f, clamp127(f) / 127.0f); }          // MULTI comb delay
inline float subBaseHz(float f) { return 1200.0f * std::pow(2.0f, -2.0f * clamp127(f) / 127.0f); }   // SUB resting cutoff
inline float gateThresholdDb(float f) { return -70.0f + 40.0f * clamp127(f) / 127.0f; }
constexpr float kXf = 0.5f;           // crossfade length (fraction of a grain cycle); a long one nulls the carrier at some notes
constexpr float kWarpMinMs = 26.0f;   // the shifters' window needs this much delay in front of them
enum Mode { kSub = 0, kWarp = 1, kMulti = 2 };

struct Settings
{
    float level = 64, time = 64, span = 64, filter = 64;
    int mode = 0;
    bool engage = true;
    float width = 64;
    bool sync = false;
    double bpm = 0.0;               // > 0 while a tempo is known
    bool bend = false;
    float bUmbra = 0, bPenumbra = 0, bDusk = 0, bFlare = 0, bGnomon = 0, bZenith = 0;
    int bHours = 0;                 // 0 stock, 1 stepped dial, 2 crawl
};

class Engine
{
public:
    Engine()
    {
        buf_.assign(kMaxDelay, 0.0f); in_.assign(kInLen, 0.0f);
        for (auto& c : comb_) { c.x.assign(kCombLen, 0.0f); c.y.assign(kCombLen, 0.0f); }
        for (int i = 0; i <= 1024; ++i)      // the grain window: a tap plays alone most of the time, crossfades over 2 x kXf of the cycle
        {
            const float p = (float)i / 1024.0f;
            auto ramp = [](float x) { return 0.5f - 0.5f * std::cos(kPi * x); };
            win_[i] = p < kXf ? ramp(p / kXf) : (p < 0.5f ? 1.0f : (p < 0.5f + kXf ? 1.0f - ramp((p - 0.5f) / kXf) : 0.0f));
        }
        prepare(48000.0f);
    }

    // Only sets the sample rate: no allocation (the plugin calls this on the audio thread).
    void prepare(float fs)
    {
        fs_ = fs < 8000.0f ? 8000.0f : fs;
        cS_ = 1.0f - std::exp(-1.0f / (0.02f * fs_));
        cT_ = 1.0f - std::exp(-1.0f / (0.09f * fs_));
        cEng_ = 1.0f - std::exp(-1.0f / (0.005f * fs_));
        cEnvA_ = 1.0f - std::exp(-1.0f / (0.002f * fs_));
        cEnvR_ = 1.0f - std::exp(-1.0f / (0.08f * fs_));
        cMode_ = 1.0f / (0.012f * fs_);
        cD_ = 1.0f - std::exp(-1.0f / (0.04f * fs_));
        dt_ = (float)kBlk / fs_;
        reset();
    }

    void reset()
    {
        std::fill(buf_.begin(), buf_.end(), 0.0f);
        std::fill(in_.begin(), in_.end(), 0.0f);
        for (auto& c : comb_) { std::fill(c.x.begin(), c.x.end(), 0.0f); std::fill(c.y.begin(), c.y.end(), 0.0f); c.pos = 0; }
        wpos_ = 0; ipos_ = 0;
        subA_ = Shifter(); subB_ = Shifter(); upIn_ = Shifter(); wUp_ = Shifter(); wDn_ = Shifter(); per_ = 0.0f; detCnt_ = 0;
        for (auto& f : lp_) f = Svf();
        loopLp_ = 0.0f; loopPrev_ = 0.0f;
        env_ = 0.0f; envN_ = 0.0f; gateG_ = 1.0f; gateTgt_ = 1.0f;
        wanderS_ = 0x9E3779B9u; wander_ = 0.0f; wanderTgt_ = 0.0f; wanderCnt_ = 1; crawl_ = 0.0f;
        modeCur_ = s_.mode; modeG_ = 0.0f;
        engF_ = tgtEngage_; first_ = true;
    }

    void set(const Settings& s)
    {
        s_ = s;
        tgtEngage_ = s.engage ? 1.0f : 0.0f;
        tgtLvl_ = levelGain(s.level);
        tgtSpan_ = clamp127(s.span) / 127.0f;
        tgtFil_ = clamp127(s.filter) / 127.0f;
        tgtWidth_ = clamp127(s.width) / 127.0f;
        if (first_)
        {
            lvl_ = tgtLvl_; span_ = tgtSpan_; fil_ = tgtFil_; width_ = tgtWidth_; engF_ = tgtEngage_;
            modeCur_ = s.mode; Tcur_ = Ttgt_ = 0.0f;
            first_ = false;
        }
    }

    // test / screen readouts
    float timeSamples() const { return Tcur_; }
    float envNorm() const { return envN_; }
    float filterHz() const { return hz_; }
    float gate() const { return gateG_; }
    int activeMode() const { return modeCur_; }
    float feedback() const { return fb_; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        int i = 0;
        while (i < n)
        {
            const int m = std::min(kBlk, n - i);
            controlStep(inL + i, inR + i, m);
            for (int k = 0; k < m; ++k) sample(inL[i + k], inR[i + k], outL[i + k], outR[i + k]);
            i += m;
        }
    }

private:
    struct Svf
    {
        float ic1 = 0.0f, ic2 = 0.0f;
        inline float lp(float x, float a1, float a2, float a3)
        {
            const float v3 = x - ic2;
            const float v1 = a1 * ic1 + a2 * v3;
            const float v2 = ic2 + a2 * ic1 + a3 * v3;
            ic1 = 2.0f * v1 - ic1;
            ic2 = 2.0f * v2 - ic2;
            return v2;
        }
        void flush() { if (std::fabs(ic1) < 1e-18f) ic1 = 0.0f; if (std::fabs(ic2) < 1e-18f) ic2 = 0.0f; }
    };
    struct Coef { float a1 = 0.0f, a2 = 0.0f, a3 = 0.0f; };
    static Coef coefFor(float hz, float fs, float k)
    {
        const float g = std::tan(kPi * std::min(hz, 0.47f * fs) / fs);
        Coef c; c.a1 = 1.0f / (1.0f + g * (g + k)); c.a2 = g * c.a1; c.a3 = g * c.a2;
        return c;
    }
    static inline float tanhA(float x) { x = x < -3.0f ? -3.0f : (x > 3.0f ? 3.0f : x); return x * (27.0f + x * x) / (27.0f + 9.0f * x * x); }

    static inline float readL(const float* b, int mask, int w, float d)
    {
        const int i = (int)d;
        const float t = d - (float)i;
        const float a = b[(w - i) & mask], c = b[(w - i - 1) & mask];
        return a + (c - a) * t;
    }
    static inline float readH(const float* b, int mask, int w, float delay)
    {
        const int i = (int)delay;
        const float t = delay - (float)i;
        const float p0 = b[(w - i + 1) & mask], p1 = b[(w - i) & mask], p2 = b[(w - i - 1) & mask], p3 = b[(w - i - 2) & mask];
        const float c1 = 0.5f * (p2 - p0), c2 = p0 - 2.5f * p1 + 2.0f * p2 - 0.5f * p3, c3 = 0.5f * (p3 - p0) + 1.5f * (p1 - p2);
        return ((c3 * t + c2) * t + c1) * t + p1;
    }

    // Two-tap overlap-add pitch shifter: the read head sweeps a window W around the centre delay c at (1 - ratio)
    // samples per sample; two taps half a window apart under Hann windows (sum = 1). ratio 0.5 = an octave down.
    struct Shifter
    {
        float ph = 0.0f;
        float Wc = 0.0f;       // the grain length now: slid to a whole number of input periods (see below)
        float per = 0.0f;      // the detected input period in samples (0 = none): set by the engine
        inline float run(const float* win, const float* b, int mask, int w, float c, float W0, float r)
        {
            // Pitch-synchronous grains. Two overlap-add taps W/2 apart add up out of phase (the carrier cancels) on notes
            // where the offset is not a whole number of cycles. So the grain length W is set to 2 n P (P = the period of
            // the played note, n whole), which makes both the tap spacing and the read-head wrap a whole number of cycles.
            // W only ever gets shorter than W0, so the centre delay c >= W0/2 still covers the sweep.
            if (Wc <= 0.0f) Wc = W0;
            float Wt = W0;
            if (per > 0.0f) { const float n = std::floor(W0 / (2.0f * per)); if (n >= 1.0f) Wt = 2.0f * n * per; }
            // W is only changed the instant a tap wraps: that tap has weight 0 and the other one sits at offset 0, so the
            // change cannot click or bend the pitch.
            const float prev = ph;
            ph += std::fabs(1.0f - r) / Wc;
            const bool wrapped = ph >= 1.0f || (prev < 0.5f && ph >= 0.5f);
            if (ph >= 1.0f) ph -= 1.0f;
            if (wrapped) Wc = Wt;
            const float W = Wc;
            float out = 0.0f;
            for (int k = 0; k < 2; ++k)
            {
                float p = ph + 0.5f * (float)k;
                if (p >= 1.0f) p -= 1.0f;
                const float off = r > 1.0f ? W * (0.5f - p) : W * (p - 0.5f);
                const float f = p * 1024.0f;
                const int fi = (int)f;
                const float wv = win[fi] + (win[fi + 1] - win[fi]) * (f - (float)fi);
                out += wv * readL(b, mask, w, c + off);
            }
            return out;
        }
    };

    struct Comb { std::vector<float> x, y; int pos = 0; };

    // At the silent moment of a mode switch: the old mode's repeats belong to another algorithm, so drop them
    void clearMode()
    {
        std::fill(buf_.begin(), buf_.end(), 0.0f);
        for (auto& c : comb_) { std::fill(c.x.begin(), c.x.end(), 0.0f); std::fill(c.y.begin(), c.y.end(), 0.0f); }
        for (auto& f : lp_) f = Svf();
        loopPrev_ = 0.0f; loopLp_ = 0.0f;
    }

    // Period of the played note, for the shifters' pitch-synchronous grains: normalised autocorrelation of the input
    // (4x decimated by averaging) every ~21 ms; 0 when the signal is not clearly periodic (chords, noise, silence).
    void detectPeriod()
    {
        constexpr int N = 256, LMIN = 8, LMAX = 160;
        float x[N + LMAX + 2];
        for (int i = 0; i < N + LMAX + 2; ++i)
        {
            const int base = ipos_ - 1 - 4 * i;
            x[i] = 0.25f * (in_[(size_t)(base & (kInLen - 1))] + in_[(size_t)((base - 1) & (kInLen - 1))] +
                            in_[(size_t)((base - 2) & (kInLen - 1))] + in_[(size_t)((base - 3) & (kInLen - 1))]);
        }
        float e0 = 0.0f;
        for (int i = 0; i < N; ++i) e0 += x[i] * x[i];
        if (!(e0 > 1e-4f)) { per_ = 0.0f; return; }
        float nr[LMAX + 2];
        float best = 0.0f;
        float el = 0.0f;
        for (int i = 0; i < N; ++i) el += x[i + LMIN - 1] * x[i + LMIN - 1];
        for (int L = LMIN - 1; L <= LMAX + 1; ++L)
        {
            if (L > LMIN - 1) el += x[N - 1 + L] * x[N - 1 + L] - x[L - 1] * x[L - 1];
            float a = 0.0f;
            for (int i = 0; i < N; ++i) a += x[i] * x[i + L];
            nr[L] = a / std::sqrt(e0 * el + 1e-12f);
            if (L >= LMIN && L <= LMAX && nr[L] > best) best = nr[L];
        }
        if (best < 0.75f) { per_ = 0.0f; return; }
        int pick = -1;                       // the first clear peak, not a multiple of the period
        for (int L = LMIN; L <= LMAX && pick < 0; ++L)
            if (nr[L] >= 0.9f * best && nr[L] >= nr[L - 1] && nr[L] >= nr[L + 1]) pick = L;
        if (pick < 0) { per_ = 0.0f; return; }
        const float a = nr[pick - 1], b = nr[pick], c = nr[pick + 1];
        const float den = a - 2.0f * b + c;
        const float frac = std::fabs(den) > 1e-9f ? 0.5f * (a - c) / den : 0.0f;
        const float P = 4.0f * ((float)pick + std::clamp(frac, -0.5f, 0.5f));
        per_ = P;
    }

    void controlStep(const float* l, const float* r, int m)
    {
        detCnt_ += m;
        if (detCnt_ >= 1024) { detCnt_ = 0; detectPeriod(); }
        subA_.per = subB_.per = upIn_.per = wUp_.per = wDn_.per = per_;
        for (int k = 0; k < m; ++k)
        {
            const float a = std::fabs(0.5f * (l[k] + r[k]));
            env_ += (a > env_ ? cEnvA_ : cEnvR_) * (a - env_);
        }
        if (!(env_ < 1e6f)) env_ = 0.0f;
        const float db = 20.0f * std::log10(env_ + 1e-5f);
        envN_ = std::clamp((db + 55.0f) / 45.0f, 0.0f, 1.0f);

        const bool bd = s_.bend;
        const float S = span_, F = fil_;
        const float pen = bd ? clamp127(s_.bPenumbra) / 127.0f : 0.0f;
        const float gno = bd ? clamp127(s_.bGnomon) / 127.0f : 0.0f;
        const float dusk = bd ? clamp127(s_.bDusk) / 127.0f : 0.0f;
        bFlare_ = bd ? clamp127(s_.bFlare) / 127.0f : 0.0f;
        bUmbra_ = bd ? clamp127(s_.bUmbra) / 127.0f : 0.0f;
        bZenith_ = bd ? clamp127(s_.bZenith) / 127.0f : 0.0f;

        // delay time: free, or a note division of the MPC's tempo
        float tv = clamp127(s_.time);
        if (bd && s_.bHours == 1) tv = std::floor(tv / 127.0f * 11.0f + 0.5f) * 127.0f / 11.0f;     // the stepped dial
        float Tms;
        if (s_.sync && s_.bpm > 0.0) Tms = kDivBeats[divIndex(tv)] * 60000.0f / (float)s_.bpm;
        else Tms = timeMsFree(tv);
        if (bd)
        {
            if (s_.bHours == 2) { crawl_ += dt_ * 0.07f; if (crawl_ >= 1.0f) crawl_ -= 1.0f; Tms *= 1.0f + 0.4f * (4.0f * std::fabs(crawl_ - 0.5f) - 1.0f); }
            if (pen > 0.0f)
            {
                wanderCnt_ -= m;
                if (wanderCnt_ <= 0)
                {
                    wanderS_ ^= wanderS_ << 13; wanderS_ ^= wanderS_ >> 17; wanderS_ ^= wanderS_ << 5;
                    wanderTgt_ = (float)(wanderS_ >> 8) * (1.0f / 8388608.0f) - 1.0f;
                    wanderCnt_ = (int)(0.35f * fs_);
                }
                wander_ += (1.0f - std::exp(-dt_ / 0.25f)) * (wanderTgt_ - wander_);
                Tms *= 1.0f + 0.18f * pen * wander_;
            }
        }
        const int md = modeCur_;
        const float minMs = s_.mode == kWarp ? kWarpMinMs : 6.0f;       // the incoming mode's limit while ducking
        const float maxMs = (float)(kMaxDelay - 4096) * 1000.0f / fs_;
        Ttgt_ = std::clamp(Tms, minMs, maxMs) * 0.001f * fs_;
        if (Tcur_ <= 0.0f) Tcur_ = Ttgt_;

        // mode ducking: fade the wet out, switch, fade back in
        if (s_.mode != modeCur_) { modeGt_ = 0.0f; }
        else modeGt_ = 1.0f;

        hz_ = 0.0f;
        const float k0 = 0.35f;
        float dampHz = 20000.0f;
        switch (md)
        {
            case kSub:
            {
                fb_ = 0.88f * S + 0.25f * gno;
                sub2_ = std::clamp((S - 0.5f) * 2.0f, 0.0f, 1.0f) * 0.7f;
                const float base = subBaseHz(F * 127.0f);
                hz_ = base * std::pow(2.0f, envN_ * 5.0f * F);
                hz_ = std::min(hz_, std::min(12000.0f, 0.45f * fs_));
                cF_[0] = coefFor(hz_, fs_, k0);
                dampHz = std::max(300.0f, hz_);
                const float thr = std::pow(10.0f, gateThresholdDb(F * 127.0f) / 20.0f);
                gateTgt_ = env_ > thr ? 1.0f : 0.0f;
                gateA_ = gateTgt_ > gateG_ ? 1.0f - std::exp(-dt_ / 0.004f) : 1.0f - std::exp(-dt_ / 0.06f);
                gateG_ += gateA_ * (gateTgt_ - gateG_);
                break;
            }
            case kWarp:
            {
                fb_ = 0.72f * S + 0.25f * gno;
                const float st = warpSemis(S * 127.0f);
                rUp_ = std::pow(2.0f, st / 12.0f);
                rDn_ = 1.0f / rUp_;
                dampHz = 6500.0f;
                break;
            }
            default:
            {
                fb_ = 0.12f + 0.70f * S + 0.25f * gno;
                const float s3 = S * 3.0f;
                tapG_[0] = std::clamp(s3 - 2.0f, 0.0f, 1.0f); tapG_[1] = std::clamp(s3 - 1.0f, 0.0f, 1.0f); tapG_[2] = std::clamp(s3, 0.0f, 1.0f);
                hz_ = multiCutHz(F * 127.0f);
                cF_[0] = coefFor(hz_, fs_, 0.9f);
                dampHz = std::max(400.0f, hz_);
                combMs_ = multiCombMs(F * 127.0f);
                break;
            }
        }
        fb_ = std::min(fb_, 1.05f);
        if (bd && dusk > 0.0f) dampHz = std::min(dampHz, 9000.0f * std::pow(0.05f, dusk));
        loopA_ = 1.0f - std::exp(-2.0f * kPi * std::min(dampHz, 0.45f * fs_) / fs_);
        for (auto& f : lp_) f.flush();
        if (std::fabs(loopLp_) < 1e-18f) loopLp_ = 0.0f;
    }

    inline void sample(float inL, float inR, float& outL, float& outR)
    {
        span_ += cS_ * (tgtSpan_ - span_);
        fil_ += cS_ * (tgtFil_ - fil_);
        width_ += cS_ * (tgtWidth_ - width_);
        lvl_ += cS_ * (tgtLvl_ - lvl_); if (std::fabs(tgtLvl_ - lvl_) < 1e-6f) lvl_ = tgtLvl_;
        engF_ += cEng_ * (tgtEngage_ - engF_); if (std::fabs(tgtEngage_ - engF_) < 1e-5f) engF_ = tgtEngage_;
        Tcur_ += cT_ * (Ttgt_ - Tcur_);
        // mode duck state
        if (modeGt_ < 0.5f)
        {
            modeG_ -= cMode_;
            if (modeG_ <= 0.0f) { modeG_ = 0.0f; modeCur_ = s_.mode; modeGt_ = 1.0f; Tcur_ = Ttgt_; clearMode(); }
        }
        else if (modeG_ < 1.0f) { modeG_ += cMode_; if (modeG_ > 1.0f) modeG_ = 1.0f; }

        const float dry[2] = { inL, inR };
        const float mono = 0.5f * (inL + inR) * engF_;
        in_[(size_t)ipos_] = mono;
        const int iw = ipos_;
        ipos_ = (ipos_ + 1) & (kInLen - 1);

        const bool bd = s_.bend;
        float wetL = 0.0f, wetR = 0.0f;
        const int w = wpos_;
        float feed = mono;       // what enters the delay line
        const float T = Tcur_;
        switch (modeCur_)
        {
            case kSub:
            {
                const float u = mono * (5.0f + 12.0f * bFlare_);
                float dsat = u < -1.0f ? -1.0f : (u > 1.0f ? 1.0f : u);
                dsat = std::floor(dsat * 512.0f + 0.5f) * (1.0f / 512.0f);
                float sig = 0.35f * dsat;
                const float s1 = subA_.run(win_, in_.data(), kInLen - 1, iw, 0.025f * fs_, 0.050f * fs_, 0.5f);
                sig += 0.9f * s1;
                if (sub2_ > 0.0f || bUmbra_ > 0.0f)
                {
                    const float s2 = subB_.run(win_, in_.data(), kInLen - 1, iw, 0.030f * fs_, 0.060f * fs_, 0.25f);
                    sig += (sub2_ + 0.8f * bUmbra_) * s2;
                }
                if (bd && bZenith_ > 0.0f) sig += 0.7f * bZenith_ * upIn_.run(win_, in_.data(), kInLen - 1, iw, 0.020f * fs_, 0.040f * fs_, 2.0f);
                feed = sig * gateG_;
                buf_[(size_t)w] = feed + fb_ * loopPrev_;
                const float rd = readH(buf_.data(), kMaxDelay - 1, w, T);
                const float fl = lp_[0].lp(rd, cF_[0].a1, cF_[0].a2, cF_[0].a3);     // resonant: only on the way out
                loopLp_ += loopA_ * (rd - loopLp_);                                  // the repeats feed back through a plain one-pole
                loopPrev_ = tanhA(loopLp_);
                wetL = wetR = fl * kWet[kSub];
                break;
            }
            case kWarp:
            {
                float x = mono;
                if (bd)
                {
                    if (bFlare_ > 0.0f) x += bFlare_ * 0.35f * std::clamp(mono * 10.0f, -1.0f, 1.0f);
                    if (bUmbra_ > 0.0f) x += 0.8f * bUmbra_ * subB_.run(win_, in_.data(), kInLen - 1, iw, 0.030f * fs_, 0.060f * fs_, 0.25f);
                    if (bZenith_ > 0.0f) x += 0.7f * bZenith_ * upIn_.run(win_, in_.data(), kInLen - 1, iw, 0.020f * fs_, 0.040f * fs_, 2.0f);
                }
                buf_[(size_t)w] = x + fb_ * loopPrev_;
                const float yu = wUp_.run(win_, buf_.data(), kMaxDelay - 1, w, std::max(T, 0.022f * fs_), 0.040f * fs_, rUp_);
                const float yd = wDn_.run(win_, buf_.data(), kMaxDelay - 1, w, std::max(T, 0.027f * fs_), 0.050f * fs_, rDn_);
                const float y = 0.6f * (yu + yd);
                loopLp_ += loopA_ * (y - loopLp_);
                loopPrev_ = tanhA(loopLp_);
                wetL = wetR = loopLp_ * kWet[kWarp] * fil_;
                break;
            }
            default:
            {
                float x = mono;
                if (bd)
                {
                    if (bFlare_ > 0.0f) x += bFlare_ * 0.35f * std::clamp(mono * 10.0f, -1.0f, 1.0f);
                    if (bUmbra_ > 0.0f) x += 0.8f * bUmbra_ * subB_.run(win_, in_.data(), kInLen - 1, iw, 0.030f * fs_, 0.060f * fs_, 0.25f);
                    if (bZenith_ > 0.0f) x += 0.7f * bZenith_ * upIn_.run(win_, in_.data(), kInLen - 1, iw, 0.020f * fs_, 0.040f * fs_, 2.0f);
                }
                buf_[(size_t)w] = x + fb_ * loopPrev_;
                float tl = 0.0f, tr = 0.0f, mainTap = 0.0f;
                static const float frac[4] = { 0.25f, 0.5f, 0.75f, 1.0f };
                const float wd = width_;
                for (int k = 0; k < 4; ++k)
                {
                    const float g = k == 3 ? 1.0f : 0.7f * tapG_[k == 0 ? 0 : (k == 1 ? 1 : 2)];
                    if (g <= 0.0f) continue;
                    const float raw = readH(buf_.data(), kMaxDelay - 1, w, std::max(2.0f, T * frac[k]));
                    if (k == 3) mainTap = raw;
                    const float v = g * raw;
                    const float gl = k == 3 ? 1.0f : ((k & 1) ? 1.0f : 1.0f - wd);
                    const float gr = k == 3 ? 1.0f : ((k & 1) ? 1.0f - wd : 1.0f);
                    tl += v * gl; tr += v * gr;
                }
                const float fl = lp_[0].lp(tl, cF_[0].a1, cF_[0].a2, cF_[0].a3);
                const float fr = lp_[1].lp(tr, cF_[0].a1, cF_[0].a2, cF_[0].a3);
                loopLp_ += loopA_ * (mainTap - loopLp_);                              // only the main tap repeats
                loopPrev_ = tanhA(loopLp_);
                // pole-zero comb on the way out: y = x + 0.7 x[n-D] + 0.5 y[n-D]
                combD_ += cD_ * (std::clamp(combMs_ * 0.001f * fs_, 4.0f, (float)(kCombLen - 8)) - combD_);   // per sample: no steps
                const float D = combD_;
                float oc[2];
                const float inc[2] = { fl, fr };
                for (int c = 0; c < 2; ++c)
                {
                    Comb& cb = comb_[c];
                    const int p = cb.pos;
                    const float xd = readL(cb.x.data(), kCombLen - 1, p, D), yd = readL(cb.y.data(), kCombLen - 1, p, D);
                    float y = inc[c] + 0.7f * xd + 0.5f * yd;
                    cb.pos = (p + 1) & (kCombLen - 1);
                    cb.x[(size_t)cb.pos] = inc[c];
                    cb.y[(size_t)cb.pos] = y;
                    oc[c] = y;
                }
                wetL = oc[0] * kWet[kMulti]; wetR = oc[1] * kWet[kMulti];
                break;
            }
        }
        wpos_ = (wpos_ + 1) & (kMaxDelay - 1);

        const float wg = modeG_ * engF_;
        outL = (dry[0] + wetL * wg) * lvl_;
        outR = (dry[1] + wetR * wg) * lvl_;
        // a bypassed pedal is the plain input, exactly
        if (engF_ <= 0.0f && modeG_ >= 1.0f) { outL = dry[0] * lvl_; outR = dry[1] * lvl_; }
    }

public:
    static constexpr float kWet[3] = { 0.18f, 0.9f, 0.21f };   // wet makeup per mode, tuned by the level test

private:
    float fs_ = 48000.0f, cD_ = 0, combD_ = 20.0f, cS_ = 0, cT_ = 0, cEng_ = 0, cEnvA_ = 0, cEnvR_ = 0, cMode_ = 0, dt_ = 0;
    Settings s_;
    std::vector<float> buf_, in_;
    Comb comb_[2];
    float win_[1026];
    int wpos_ = 0, ipos_ = 0;
    Shifter subA_, subB_, upIn_, wUp_, wDn_;
    float per_ = 0.0f;
    int detCnt_ = 0;
    Svf lp_[2];
    Coef cF_[1];
    float loopLp_ = 0, loopPrev_ = 0, loopA_ = 0.5f;
    float env_ = 0, envN_ = 0, gateG_ = 1, gateTgt_ = 1, gateA_ = 0;
    float lvl_ = 1, span_ = 0.5f, fil_ = 0.5f, width_ = 0.5f, engF_ = 1;
    float tgtLvl_ = 1, tgtSpan_ = 0.5f, tgtFil_ = 0.5f, tgtWidth_ = 0.5f, tgtEngage_ = 1;
    float Tcur_ = 0, Ttgt_ = 0, fb_ = 0, sub2_ = 0, rUp_ = 2, rDn_ = 0.5f, tapG_[3] = { 0, 0, 0 }, combMs_ = 1, hz_ = 0;
    float bFlare_ = 0, bUmbra_ = 0, bZenith_ = 0;
    uint32_t wanderS_ = 1;
    float wander_ = 0, wanderTgt_ = 0, crawl_ = 0;
    int wanderCnt_ = 1;
    int modeCur_ = 0;
    float modeG_ = 0.0f, modeGt_ = 1.0f;
    bool first_ = true;
};

}  // namespace shd
