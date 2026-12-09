# Shadowz design notes

## Sources
- Manual: EQD Time Shadows V2 (kept at briefs/Shadowz-ref/manual.pdf / manual.txt).
- Product page (Death By Audio), photo: briefs/Shadowz-ref/photo_front.jpg (front), photo_black.jpg.

## Our reading
- Three modes (SUB, WARP, MULTI) read from the toggle and manual; sweep ranges, wet levels and slot defaults are ours,
  tuned by measurement (level within +1 dB of bypass at Init).
- Time follows MPC tempo (divisions 1/16 to 1 bar) with free fallback when SYNC is off or the host gives no tempo.
- Mode switch: 12 ms duck, loop state cleared. Time knob glides tape-style by design.
- Two-tap shifters null the carrier when the tap spacing is not a whole number of cycles. Fix: a period detector (autocorrelation, every 21 ms) sets the grain length to 2nP, changed only at a tap wrap. Sub level E2-E6, every semitone: min -0.4 dB / max +2 dB re mean (sine and saw). Chords/noise use fixed grains. WARP minimum delay about 26 ms.

## Photo vs ours (differences)
- Delay-time, span-arrow and filter-slope glyphs under the labels are not drawn.
- The EQD/DBA bracket and sunburst are replaced by our own sun and SUB/MULTI legends.
- The jacks on the top edge are not drawn; the OUT / DC / IN band is kept.
- All maker lines replaced by SHADOWZ, GREASYCRATEZ and our tagline.
- Contour lines are our own generated pattern (not traced); the fan round the footswitch is our sundial rays.
- Face is narrower and lines are denser because the screen is only 628 px tall; no real preset-slot LED glow.
- Level, Width, Exp, Exp To, Sync and touch shortcuts live on an outboard panel (not on the pedal).

## Q-Link plan
Four vertical columns on PEDAL (A Time/Filter, B Span/Preset, C Mode/Recall/Save/Engage, D Level/Width/Exp/Sync); BENT
two columns.

## Reskin 2026-12-08

Real pedal vs ours (skin only; all controls and Q-Link slots unchanged):
- Enclosure: satin silver, rolled edge, sparkle grain, soft bench shadow. Ours matches; rounded die-cast corners drawn.
- Print: one violet ink moire, crisp edges. Ours: our own level-line pattern (sundial rings from the footswitch, record
  grooves every fourth band, fan from the LED); silver cut-outs sit behind the mode legends and the Recall legend as on
  the real box. The real one has more serpentine S-bends mid-face; ours is rounder near the footswitch.
- Header: violet strip OUT / DC symbol / IN. Footer: violet strip with GREASYCRATEZ and tagline (the real footer carries
  the makers' two names).
- Knobs: spun-aluminium cap with conic reflection in a thin black knurled ring and a black pointer nose; exact over all frames.
- Labels: violet block capitals with white outline directly on the print, no plates; values in slim violet slots (needed
  for the MPC's own value text).
- Mode toggle: nickel hex nut and bat, three legends on a bracket (ours SUB / WARP / MULTI). Recall: lit dome switch
  (green live / red preset). SAVE is our extra key. LED: red jewel with glints and glow. One footswitch: nickel hex nut,
  collar, warm flat button.
- Wordmark: SHADOWZ, Z filled with the print's bands, long drop shadow to the lower right.
- Outboard panel: print inverted; Q-Link frame for LEVEL / WIDTH / EXP / SYNC now encloses the printed names (names moved
  under the knobs).
Still differs from the photo: no small diagrams under the labels (time / span / filter glyphs), no second-language style
maker lines, the footswitch hex is a little larger, the print is less serpentine, and the Z-only fill replaces the real
word's fully outlined letters. Not seen on the MPC screen.
