// shadow_params.h - Shadowz parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// The real pedal has an expression jack and six preset slots but no MIDI CCs, so there is no CC map. Every knob
// parameter is 0..127 (like the rest of the family); the value text on the screen shows the real unit (ms, %).

#pragma once

namespace shp {

enum P
{
    kLevel,                                     // ours: output level. Parameter 0 is nudged by the host on load.
    // --- pedal face: TIME, SPAN, FILTER, the mode toggle, PRESET, Save/Recall, the footswitch -----------------------
    kTime, kSpan, kFilter,                      // the three knobs
    kMode,                                      // the three-way toggle: SUB / WARP / MULTI
    kPreset,                                    // the rotary: slots 1..6
    kRecall,                                    // the lit Save/Recall switch: off = LIVE (green), on = PRESET (red)
    kSave,                                      // the same switch held: each touch writes the playing settings to the slot
    kEngage,                                    // the footswitch (the footswitch hold of the pedal = the Recall switch)
    // --- ours, on the outboard panel -------------------------------------------------------------------------------
    kWidth,                                     // MULTI: how far apart the taps sit in the stereo field
    kSync,                                      // TIME steps note divisions of the MPC tempo
    kExpTo,                                     // the expression jack's assignment: Off / Time / Span / Filter
    kExp,                                       // the expression pedal itself (a plain knob here)
    // --- BENT page: circuit bends, all inert while Bend is down ------------------------------------------------------
    kBUmbra, kBPenumbra, kBDusk, kBFlare, kBGnomon, kBZenith, kBHours, kBend,
    kNumParams
};

}  // namespace shp
