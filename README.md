# Shadowz

![Shadowz](docs/screenshots/shadowz.png)

A subharmonic / pitch-shifting / multi-tap delay for Akai MPC standalones. Modelled on the Time Shadows II pedal
(EarthQuaker Devices x Death By Audio), a GreasyCratez recreation: our own code and art, no brand, logo or text of the
original anywhere in the plugin. Three delay "modes" share one feedback loop, a mood-named preset rotary with six
slots, MPC tempo sync, stereo width, an expression target and a BENT page of circuit bends.

- uid `Shdz`, version 0.2.0, effect (stereo in / stereo out), BENT rev GC-47 (brick board, a sundial in the copper).
- Needs MPC OS 3.10.1 or later with External Plugin Support on. On the MPC Sample it runs as Knob FX (see below).
- Status: 0.2.0 (2026-12-18): skin only, the 3D face (below). Built and tested offline; tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-19.
- Earlier: 0.1.2 (2026-12-10): skin only: the status LEDs glow when on and stay dark when off, so a footswitch's state reads at a glance (`tools/led_glow.py`). Built and tested offline 2026-12-10 (validator 0 errors / 0 warnings, host_sim PASS, Q-Links unchanged), released on GitHub 2026-12-10; tested on the MPC Key 61 (MPC OS 3.10.1.12) on 2026-12-10.
- Earlier: 0.1.0 built and tested offline 2026-12-08; installed on the MPC Key 61 2026-12-08.
- 0.1.1: skin only (new face, hardware and outboard panel); built and tested offline 2026-12-08; installed on the MPC Key 61 2026-12-08 (app restarted).

## Look

A path-traced 3D pedal lying on a butcher-block desk, with the control deck beside it. The pedal is an upright
satin-silver die-cast box printed in one violet ink: a crisp moire of our own (rings that open from the footswitch like a
sundial's shadows and double as record grooves), a violet OUT / power / IN header, white-outlined violet block capitals
with our own small signs under them, four spun-aluminium knobs in black knurled rings, a nickel mini toggle for the mode,
a lit Recall dome, a SAVE key, a red LED jewel, a hex-nut footswitch with its warm button, jacks on the back and the
right wall, the SHADOWZ wordmark and the Greasy.wtf mark in the violet footer. The deck is the same print inverted
(violet ground, silver lettering): the four Q-Link columns with their values, keys for the mode, the expression target
and the six preset slots.

## Controls

PEDAL page: the controls sit on the deck and again as touch controls on the pedal. TIME (25 ms to 1.4 s, or a note division with SYNC), SPAN (repeats; in SUB it also adds a second sub
octave above 50 %, in WARP it sets the interval 3 to 12 semitones, in MULTI it sets the tap spread), FILTER (SUB:
envelope-following low-pass plus input gate; WARP: wet level; MULTI: low-pass cutoff plus comb), PRESET (slot 1-6),
the mode toggle, SAVE, the lit Recall switch and the footswitch (engage). Deck only: LEVEL, WIDTH, EXP, EXP TO, SYNC.

Modes: SUB (fuzzed delay with a polyphonic -12 st sub, -24 st second sub), WARP (two shifters, repeats climb and
fall), MULTI (four taps, resonant low-pass, pole-zero comb).

## Pages and Q-Links (columns, top to bottom)

| Page | Column 1 | Column 2 | Column 3 | Column 4 |
|---|---|---|---|---|
| PEDAL | Time, Filter | Span, Preset | Mode, Recall, Save, Engage | Level, Width, Exp, Sync |
| BENT | Umbra, Penumbra, Dusk, Flare | Gnomon, Zenith, Hours, Bend | | |

## MPC Sample (Knob FX)

| | Knob 1 | Knob 2 | Knob 3 |
|---|---|---|---|
| Normal | Time | Span | Filter |
| Shift | Mode | Width | Sync |

Program 0 "Init" works with only these six: engaged, SUB mode, Sync off, live (no slot recall), BENT off.

## Programs

Init, Sundial Subs, Total Eclipse, Gate Keeper, Long Shadows, Rise And Fall, Half Light, Dusk Chorus, Space Cave, Icy
Shimmer, Short And Wide, Synced Dial, Bounce Four, plus Bent: Umbra, Bent: Crawling Hour, Bent: Burnt Gnomon,
Bent: Zenith, Bent: Stepped Dial.

## Measured (tests/dsp_test.cpp, all pass)

Sub intervals exact to 0.0 cents (200 to 100 Hz, 50 Hz second sub); WARP 3 / 7.5 / 12 st within 0.2 cents; free and
synced delay times within 0.4 ms; SUB filter 300 Hz to 9.6 kHz following the envelope; feedback tails die at 100 %
SPAN; Bend Off bit-identical; Init within +0.8 dB of bypass. CPU about 0.3 % of one PC core, 560 KB per instance.

## Not implemented / our reading

The real pedal's exact circuit and presets are not copied; the sweep ranges, wet levels and slot defaults are our
reading of its manual (docs/DESIGN.md). The shifters' grains lock to the played note's period (sub level flat within 0.5 dB, E2 to E6); chords and
noise fall back to fixed grains and can thin out on some notes. WARP has a minimum delay of about 26 ms. No MIDI (effect).

## Licence and Contact

MIT (see LICENSE). Fonts: Barlow, Sedgwick Ave (OFL).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Changes

* **0.2.0** (2026-12-18): Skin only: a new 3D pedal page (rendered box, knobs, toggle and switches on a butcher-block desk,
  control deck beside it), and the Greasy.wtf mark in place of the old text signature. Sound, parameters and Q-Link
  assignments unchanged; the BENT page is the same.
* **0.1.3** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.2** (2026-12-10): The status LED now glows when the pedal is on and stays dark when it is off, so the
  footswitch's state reads at a glance on the MPC screen. Skin only: sound, parameters and Q-Links unchanged.
* **0.1.1** (2026-12-09): First release: pedal face, SUB / WARP / MULTI modes, six preset slots with Save and Recall, expression, MPC tempo sync, BENT page, 18 programs.
