// shadow_map.h - parameter defaults, the plain-value -> engine Settings map and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.

#pragma once

#include "shadow_engine.h"
#include "shadow_params.h"

#include <algorithm>
#include <cmath>
#include <initializer_list>

namespace shp {

// Plain defaults, in parameter order (knobs 0..127, choices = index, switches 0/1).
constexpr float kDef[kNumParams] = {
    64,                       // Level: unity
    64, 56, 64,               // Time, Span, Filter
    0, 0, 0, 0, 1,            // Mode SUB, Preset 1, Recall off (live), Save, Engage on
    64, 0, 0, 0,              // Width, Sync off, Exp To off, Exp
    0, 0, 0, 0, 0, 0, 0, 0,   // BENT
};

inline shd::Settings toSettings(const float* v)
{
    auto i = [&](int k) { return (int)std::lround(v[k]); };
    auto b = [&](int k) { return v[k] >= 0.5f; };
    shd::Settings s;
    s.level = v[kLevel]; s.time = v[kTime]; s.span = v[kSpan]; s.filter = v[kFilter];
    s.mode = std::clamp(i(kMode), 0, 2);
    s.engage = b(kEngage);
    s.width = v[kWidth];
    s.sync = b(kSync);
    s.bend = b(kBend);
    s.bUmbra = v[kBUmbra]; s.bPenumbra = v[kBPenumbra]; s.bDusk = v[kBDusk]; s.bFlare = v[kBFlare]; s.bGnomon = v[kBGnomon];
    s.bZenith = v[kBZenith];
    s.bHours = std::clamp(i(kBHours), 0, 2);
    return s;
}

// The six factory preset slots of the rotary (Time, Span, Filter, Mode); the user overwrites them with Save.
struct SlotInit { float time, span, filter; int mode; };
constexpr SlotInit kSlotInit[6] = {
    { 70, 80, 80, 0 }, { 100, 70, 90, 1 }, { 60, 60, 40, 2 }, { 40, 50, 110, 0 }, { 70, 100, 80, 1 }, { 110, 110, 90, 2 },
};

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Factory programs, each built around a different part of the pedal. The last five carry bends.
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        { "Sundial Subs", { { kMode, 0 }, { kTime, 70 }, { kSpan, 80 }, { kFilter, 80 } } },
        { "Total Eclipse", { { kMode, 0 }, { kTime, 110 }, { kSpan, 110 }, { kFilter, 100 } } },
        { "Gate Keeper", { { kMode, 0 }, { kTime, 40 }, { kSpan, 50 }, { kFilter, 112 } } },
        { "Long Shadows", { { kMode, 1 }, { kTime, 100 }, { kSpan, 70 }, { kFilter, 90 } } },
        { "Rise And Fall", { { kMode, 1 }, { kTime, 70 }, { kSpan, 110 }, { kFilter, 80 } } },
        { "Half Light", { { kMode, 1 }, { kTime, 50 }, { kSpan, 20 }, { kFilter, 70 } } },
        { "Dusk Chorus", { { kMode, 2 }, { kTime, 60 }, { kSpan, 60 }, { kFilter, 40 } } },
        { "Space Cave", { { kMode, 2 }, { kTime, 110 }, { kSpan, 110 }, { kFilter, 90 }, { kWidth, 127 } } },
        { "Icy Shimmer", { { kMode, 2 }, { kTime, 30 }, { kSpan, 40 }, { kFilter, 10 } } },
        { "Short And Wide", { { kMode, 2 }, { kTime, 20 }, { kSpan, 120 }, { kFilter, 70 }, { kWidth, 110 } } },
        { "Synced Dial", { { kMode, 0 }, { kSync, 1 }, { kTime, 40 }, { kSpan, 70 }, { kFilter, 70 } } },
        { "Bounce Four", { { kMode, 2 }, { kSync, 1 }, { kTime, 50 }, { kSpan, 90 }, { kFilter, 50 }, { kWidth, 100 } } },
        { "Bent: Umbra", { { kBend, 1 }, { kBUmbra, 100 }, { kMode, 1 }, { kTime, 70 }, { kSpan, 80 }, { kFilter, 90 } } },
        { "Bent: Crawling Hour", { { kBend, 1 }, { kBHours, 2 }, { kBPenumbra, 70 }, { kMode, 2 }, { kTime, 80 }, { kSpan, 80 } } },
        { "Bent: Burnt Gnomon", { { kBend, 1 }, { kBGnomon, 90 }, { kBFlare, 60 }, { kBDusk, 60 }, { kMode, 0 }, { kSpan, 70 } } },
        { "Bent: Zenith", { { kBend, 1 }, { kBZenith, 100 }, { kMode, 2 }, { kTime, 60 }, { kSpan, 70 }, { kFilter, 50 } } },
        { "Bent: Stepped Dial", { { kBend, 1 }, { kBHours, 1 }, { kBFlare, 40 }, { kMode, 0 }, { kTime, 60 }, { kSpan, 90 }, { kFilter, 90 } } },
    };
    return p;
}

}  // namespace shp
