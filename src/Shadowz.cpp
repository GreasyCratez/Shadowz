// Shadowz.cpp - Shadowz: a three-mode subharmonic multi-delay insert effect for standalone MPCs, modelled on the Time
// Shadows II pedal (TIME / SPAN / FILTER, a three-way mode switch, six preset slots, an expression jack).
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/shadow_engine.h (signal flow in its header), the parameter list in src/shadow_params.h, the
// defaults / settings map / factory programs in src/shadow_map.h (shared with the tests). This file feeds the engine,
// follows the MPC tempo, runs the six preset slots and the expression assignment, and formats the values.
//
// Presets, the pedal's way: the slots store TIME, SPAN, FILTER and the mode. Switching the Save/Recall switch to PRESET
// (or turning the rotary while it is red) plays the slot's values without moving any knob; a stored value plays until its
// own control is touched, then the control takes over (so an edit "changes only what you move"). SAVE writes what is
// playing into the slot under the rotary. The six slots are saved with the project (saveExtraState).
//
// Threads (the MoodRing 0.1.3 way): Shadowz never calls the host, never writes its own parameters and starts no
// threads. prepare() / reset() can arrive on the UI thread while process() runs (host contract), so they only raise a
// flag and the engine is reset at the start of the next block, on the audio thread. The footswitch LED and the
// Save/Recall lamp are drawn by the skin straight from Engage / Recall.
//
// MIDI: the MPC gives effects no MIDI and the real pedal has none, so there is no MIDI code.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "shadow_engine.h"
#include "shadow_map.h"
#include "shadow_params.h"
#include "shadow_presets.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using namespace shp;

class Shadowz : public mpc::Plugin
{
public:
    Shadowz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, kDef[idx], "", 0)); };
        auto sw = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, kDef[idx] >= 0.5f)); };
        knob("level", "Level", kLevel);
        // pedal face
        knob("time", "Time", kTime);
        knob("span", "Span", kSpan);
        knob("filter", "Filter", kFilter);
        addParam(choiceParam("mode", "Mode", { "Sub", "Warp", "Multi" }, (int)kDef[kMode]));
        addParam(choiceParam("preset", "Preset", { "1", "2", "3", "4", "5", "6" }, (int)kDef[kPreset]));
        sw("recall", "Recall", kRecall);
        { Param p = boolParam("save", "Save", false); p.automatable = false; addParam(p); }
        sw("engage", "Engage", kEngage);
        // ours
        knob("width", "Width", kWidth);
        sw("sync", "Sync", kSync);
        addParam(choiceParam("expto", "Exp To", { "Off", "Time", "Span", "Filter" }, 0));
        knob("exp", "Exp", kExp);
        // BENT page: circuit bends on the board. Plugin-only; inert while Bend is down.
        knob("b_umbra", "Umbra", kBUmbra);          // a lead from the input to a second divider: a -2 octave voice in every mode
        knob("b_penumbra", "Penumbra", kBPenumbra); // finger on the clock crystal: the delay time drifts
        knob("b_dusk", "Dusk", kBDusk);             // a cap across the loop filter: darker and darker repeats
        knob("b_flare", "Flare", kBFlare);          // the input stage run hot: a clipped copy joins the delay in every mode
        knob("b_gnomon", "Gnomon", kBGnomon);       // a bodge across the feedback pot: more repeats than the knob allows
        knob("b_zenith", "Zenith", kBZenith);       // the shifter's clock jumpered up: an octave-up voice joins the input
        addParam(choiceParam("b_hours", "Hours", { "Stock", "Stepped", "Crawl" }, 0));   // the clock: stock, a 12-step dial, a slow crawl
        addParam(boolParam("b_bend", "Bend", false));                                    // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Shadowz: parameter count mismatch");
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) { engine_.reset(); pre_.lastSave = getNormalised(kSave); pre_.reapply.store(true); }
        updatePresets();

        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = param(i).toPlain(getNormalised(i));
        // the controls the presets own: the held / effective values
        v[kTime] = pre_.eff[0]; v[kSpan] = pre_.eff[1]; v[kFilter] = pre_.eff[2]; v[kMode] = pre_.eff[3];
        // the expression jack: its target follows the pedal (the panel control is overridden while one is assigned)
        const int exTo = (int)std::lround(v[kExpTo]);
        if (exTo == 1) v[kTime] = v[kExp]; else if (exTo == 2) v[kSpan] = v[kExp]; else if (exTo == 3) v[kFilter] = v[kExp];
        shd::Settings s = toSettings(v);
        double bpm = 0.0;
        if (s.sync && ctx.transport.playing && ctx.transport.tempoValid) bpm = std::clamp(ctx.transport.bpm, 20.0, 400.0);
        s.bpm = bpm;
        lastBpm_.store((float)bpm, std::memory_order_relaxed);
        engine_.set(s);

        const int n = ctx.numFrames;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x / 127.0f * 100.0f)); return std::string(buf); };
        switch (index)
        {
            case kLevel:
            {
                const float g = shd::levelGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kTime:
            {
                if (getBool(kSync) && lastBpm_.load(std::memory_order_relaxed) > 0.0f) { out = shd::divName(shd::divIndex(v)); return true; }
                const float t = shd::timeMsFree(v);
                if (t < 1000.0f) std::snprintf(buf, sizeof buf, "%.0f ms", t);
                else std::snprintf(buf, sizeof buf, "%.2f s", t / 1000.0f);
                out = buf; return true;
            }
            case kSpan: case kFilter: case kWidth: case kExp:
                out = pct(v); return true;
            case kBUmbra: case kBPenumbra: case kBDusk: case kBFlare: case kBGnomon: case kBZenith:
                if (iv <= 0) { out = "Off"; return true; }
                out = pct(v); return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

    // ----- the six preset slots: saved with the project -------------------------------------------------------------
    // "SHS1" | u32 slots | f32 x 4 x slots   (UI thread; the slots are atomics, the audio thread reads them on recall)
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        auto put = [&](const void* p, size_t n) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + n); };
        const uint32_t magic = kMagic, ns = 6;
        put(&magic, 4); put(&ns, 4);
        for (int s = 0; s < 6; ++s) for (int c = 0; c < 4; ++c) { const float f = pre_.slot[s][c].load(); put(&f, 4); }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0, ns = 0;
        if (data == nullptr || size < 8) return;
        std::memcpy(&magic, data, 4); std::memcpy(&ns, data + 4, 4);
        if (magic != kMagic || ns != 6 || size < 8 + 6 * 4 * sizeof(float)) return;
        size_t pos = 8;
        for (int s = 0; s < 6; ++s)
            for (int c = 0; c < 4; ++c) { float f; std::memcpy(&f, data + pos, 4); pos += 4; pre_.slot[s][c].store(std::isfinite(f) ? f : 0.0f); }
        pre_.reapply.store(true, std::memory_order_release);   // a project saved in PRESET mode plays its slot again
    }

private:
    static constexpr uint32_t kMagic = 0x31534853;   // "SHS1"

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Shadowz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('S', 'h', 'd', 'z');   // == "uid" in plugin.json
        i.version = 1030;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    static constexpr int kCtl[4] = { kTime, kSpan, kFilter, kMode };

    void updatePresets()
    {
        float norm[4], plain[4];
        for (int c = 0; c < 4; ++c) { norm[c] = getNormalised(kCtl[c]); plain[c] = param(kCtl[c]).toPlain(norm[c]); }
        pre_.update(norm, plain, getNormalised(kSave), getBool(kRecall), getInt(kPreset));
    }

    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    shd::Engine engine_;
    double fs_ = 48000.0;
    std::atomic<float> lastBpm_{ 0.0f };
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    PresetLogic pre_;
};

GC_PLUGIN_ENTRY(Shadowz)
