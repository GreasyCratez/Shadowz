// shadow_presets.h - the pedal's six preset slots and the Live / Preset switch (pure logic: shared by the plugin and
// the tests, no host calls).
//
// SPDX-License-Identifier: MIT
//
// The slots store TIME, SPAN, FILTER and the mode. In PRESET mode (the Save/Recall switch red) the slot's values play
// without any knob moving; a stored value plays until its own control is moved, then the control takes over ("any
// controls that are not changed remain as saved"). SAVE (each change of its parameter is one press) writes what is
// playing now into the slot under the rotary, in LIVE or PRESET mode. update() runs on the audio thread; the slots are
// atomics so the UI thread can save and load them with the project.

#pragma once

#include "shadow_map.h"

#include <atomic>

namespace shp {

struct PresetLogic
{
    std::atomic<float> slot[6][4];     // plain values: Time, Span, Filter, Mode
    std::atomic<bool> reapply{ true };
    float eff[4] = { 64.0f, 56.0f, 64.0f, 0.0f };     // what the engine plays
    float heldAt[4] = { 0, 0, 0, 0 };
    bool held[4] = { false, false, false, false };
    float lastSave = 0.0f;
    bool lastRecall = false;
    int lastPreset = 0;

    PresetLogic()
    {
        for (int s = 0; s < 6; ++s)
        {
            slot[s][0].store(kSlotInit[s].time); slot[s][1].store(kSlotInit[s].span);
            slot[s][2].store(kSlotInit[s].filter); slot[s][3].store((float)kSlotInit[s].mode);
        }
    }

    // norm[c]: the four controls' normalised values; plain[c]: their plain values; save: the Save parameter (normalised)
    void update(const float* norm, const float* plain, float save, bool recall, int preset)
    {
        const int pr = preset < 0 ? 0 : (preset > 5 ? 5 : preset);
        if (save != lastSave)
        {
            lastSave = save;
            for (int c = 0; c < 4; ++c) slot[pr][c].store(eff[c]);
        }
        const bool re = reapply.exchange(false, std::memory_order_acq_rel);
        if (re || recall != lastRecall || (recall && pr != lastPreset))
        {
            for (int c = 0; c < 4; ++c)
            {
                held[c] = recall;
                if (recall) { eff[c] = slot[pr][c].load(); heldAt[c] = norm[c]; }
            }
        }
        lastRecall = recall; lastPreset = pr;
        for (int c = 0; c < 4; ++c)
        {
            if (held[c] && norm[c] == heldAt[c]) continue;      // control untouched: the slot keeps playing
            held[c] = false;
            eff[c] = plain[c];
        }
    }
};

}  // namespace shp
