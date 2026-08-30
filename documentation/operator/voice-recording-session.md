# Parent voice-recording session (storytime spike 2)

Zero-shot cloning reference recordings for the storytime narrator voices.
Each parent records **3 takes of ~20 seconds** (one paragraph per take, below).
The engines clone cadence, pauses, and energy — not just timbre — so read in your
**actual bedtime-story voice**: warm, unhurried, a little animated. A flat reference
yields a flat narrator forever.

## Setup

- Quiet, soft-furnished room (a closet full of clothes works great). No fans/HVAC hum.
- Phone or mic **6–8 inches away, slightly off-axis** (not directly in front of your mouth).
- **Turn OFF** OS/app noise suppression and auto-gain (on iPhone Voice Memos: Settings →
  Voice Memos → Audio Quality → Lossless; avoid speakerphone/AirPods mics).
- Check playback: no clipping, no echo, your voice sounds like you.
- One take = one paragraph, read straight through; small stumbles are fine, restart the
  take if it's a big one.

## Naming + delivery

Save as `mom_take1..3` and `dad_take1..3` (WAV or the phone's native m4a — we convert).
Drop them anywhere convenient (e.g. `data/storytime/raw-recordings/`) and tell Claude.
Recordings are stored engine-agnostically (raw audio + this transcript) so they survive
engine swaps and support A/B auditions.

## Take 1 — warm and steady

> Once upon a time, in a little house at the edge of a great green wood, there lived a
> small brave mouse named Pip. Every night, when the moon climbed over the treetops,
> Pip would tuck his whiskers under his blanket and listen to the wind singing through
> the leaves, soft and slow, like a lullaby just for him.

## Take 2 — questions and wonder

> "What do you think is over that hill?" asked the little fox, wiggling her ears.
> Nobody knew — not the owl, not the turtle, not even the wise old bear. So they packed
> a basket with blueberries and honey bread, and off they went together, up and up and
> up, until the whole world stretched out below them like a quilt.

## Take 3 — gentle excitement, winding down

> The dragon wasn't scary at all — he was shy! He hid his big green nose behind his
> wings and peeked out with one golden eye. "Would you like to be friends?" whispered
> Mira, holding out her hand. And that is exactly how the very best adventure began.
> But that, my love, is a story for tomorrow night. Sleep tight.
