# Parent voice-recording session (storytime spike 2)

Each parent records **five short files in one sitting** -- three reference
takes plus two page reads, about ten minutes, once. Two parents = **ten files**.

There is also a **sixth ask, for one non-family adult of each gender** (Part 3).
It is small, it is not optional if the audition is to be able to say yes, and
it is explained below.

The engines clone cadence, pauses, and energy, not just timbre, so read in your
**actual bedtime-story voice**: warm, unhurried, a little animated. A flat
reference yields a flat narrator forever.

## What you are recording, and why

| Part | Files (per parent) | What it is for | Length |
|---|---|---|---|
| **1. Three reference takes** | `mom_take1`, `mom_take2`, `mom_take3` (or `dad_take1..3`) | the material the cloning engine listens to in order to learn your voice | **22-28 s** each |
| **2. Two page reads** | `mom_page1`, `mom_page2` (or `dad_page1`, `dad_page2`) | the **human ceiling**: you reading the exact two pages the synthetic voices will read | **35-45 s** each |

Part 2 is the human ceiling that every synthetic voice is measured against, so
if it is recorded differently -- different room, different mic, different day,
or different words -- the comparison is invalid and the whole family listening
session gets thrown out.

Practical consequence: **record Part 1 and Part 2 in the same sitting**, in the
same room, at the same mic distance, with the same settings. Do not come back
tomorrow to do the page reads.

The Part 2 page reads are deliberately **never** fed to an engine as a cloning
reference. That is what makes them a ceiling rather than a mirror.

## How long each file may be -- the machine rejects the rest

Every file you deliver goes through an automatic capture check before anything
is rendered from it. Length is one of the things it checks, and **the two kinds
of file have different windows**. These are the numbers in the code
(`scripts\storytime_spike2.py`), not a guideline:

| File | Accepted | Rejected outright |
|---|---|---|
| a **take** (`*_take1..3`) | **15.0 - 30.0 s** | under 8 s or over 40 s -- read as a malformed file, not a short take |
| a **page read** (`*_page1`, `*_page2`) | **20.0 - 100.0 s** | under 12 s or over 150 s |

A file outside the accepted window is **re-recorded, never used anyway**, so
this matters to you before you record, not after.

**Takes are the tight one.** Each Part 1 paragraph is about 60 words. Read at a
warm bedtime pace it lands near **22-28 s**, comfortably inside the window --
but add long dramatic pauses and it crosses **30 s** and is rejected. The fix is
fewer and shorter pauses, never a different or shortened paragraph. **Time your
first take.** If it read 33 s, do the rest a touch brisker; if it read 12 s, you
are rushing.

**Page reads are the roomy one.** Each page is about 80 words and should take
roughly **35-45 s** at bedtime pace. The window is 20-100 s, so you have room:
take your time, these really are not timed.

The check also looks at **peak level** (must stay below -1.0 dBFS -- no
clipping) and at the **room tone** in the gaps between your phrases. Room tone
has to land inside a **band**, not just under a ceiling:

| Room tone | Verdict | Why |
|---|---|---|
| louder than **-50 dBFS** | rejected | too noisy -- a fan, HVAC hum, a TV next door |
| between **-50 and -75 dBFS** | accepted | a real quiet room on a phone |
| quieter than **-75 dBFS** | rejected as **"not a microphone recording"** | a room, a preamp and a converter all make a little noise. Silence that perfect is not a quiet room, it is processing |

That last row is the one that catches honest people out, and it has exactly one
common cause: **noise suppression**. Modern phones and call apps will happily
scrub the gaps between your sentences down to digital silence, and the tool
refuses the file. It is also the reason the setup list below says to turn
suppression and auto-gain off -- that is not a nicety, it is a hard gate.
(The other cause is handing over a computer-generated voice as a "recording",
which is what the check was actually built to stop.)

Peak level and the room-tone band are identical for both kinds of file; only
the length window differs.

**Not checked by the machine, so it is on you: one speaker.** Nothing in the
tool detects a second voice, so a child chiming in mid-take is cloned along with
you. Re-record it.

## Setup (do this once, then change nothing)

- Quiet, soft-furnished room (a closet full of clothes works great). No fans or
  HVAC hum.
- Phone or mic **6-8 inches away, slightly off-axis** (not straight in front of
  your mouth).
- **Turn OFF** OS/app noise suppression and auto-gain. On iPhone Voice Memos:
  Settings -> Voice Memos -> Audio Quality -> Lossless. Avoid speakerphone and
  AirPods mics. **This one is machine-enforced**: suppression flattens the gaps
  between phrases to digital silence and the file is rejected outright as "not a
  microphone recording" (see the room-tone band above).
- Check playback before you record all five: no clipping, no echo, your voice
  sounds like you.
- Read each file straight through. Small stumbles are fine; if it is a big one,
  restart that file.

## Naming + delivery

Save with these stems **exactly** -- lowercase, underscore, no spaces. The
audition tooling globs on them, and a file named anything else is simply not
found.

```
mom_take1   mom_take2   mom_take3      dad_take1   dad_take2   dad_take3
mom_page1   mom_page2                  dad_page1   dad_page2
```

Extension may be `.wav`, `.m4a`, or `.mp3` -- we convert. Keep exactly one
extension per stem (`mom_take1.m4a` **or** `mom_take1.wav`, never both).

Put all ten files in one place:

```
$env:USERPROFILE\dev\toybox\data\storytime\raw-recordings\
```

That directory is gitignored, so family voice audio is never committed. Drop
the files there and tell Claude.

The three takes must be **three genuinely different recordings**. Do not copy
one file under three names or re-export one recording three times -- the tool
compares both the file bytes and the decoded audio and refuses the set. One of
the audition's own checks asks "does the answer survive re-cloning from a
different take?", and that measures nothing if the takes are the same take.

---

## Part 1 -- the three reference takes (22-28 seconds each)

One paragraph per take, read straight through.

### Take 1 (`*_take1`) -- warm and steady

> Once upon a time, in a little house at the edge of a great green wood, there lived a
> small brave mouse named Pip. Every night, when the moon climbed over the treetops,
> Pip would tuck his whiskers under his blanket and listen to the wind singing through
> the leaves, soft and slow, like a lullaby just for him.

### Take 2 (`*_take2`) -- questions and wonder

> "What do you think is over that hill?" asked the little fox, wiggling her ears.
> Nobody knew -- not the owl, not the turtle, not even the wise old bear. So they packed
> a basket with blueberries and honey bread, and off they went together, up and up and
> up, until the whole world stretched out below them like a quilt.

### Take 3 (`*_take3`) -- gentle excitement, winding down

> The dragon wasn't scary at all -- he was shy! He hid his big green nose behind his
> wings and peeked out with one golden eye. "Would you like to be friends?" whispered
> Mira, holding out her hand. And that is exactly how the very best adventure began.
> But that, my love, is a story for tomorrow night. Sleep tight.

---

## Part 2 -- the two page reads (the human ceiling)

Same sitting, same room, same mic. Two more files: one for page 1, one for
page 2.

- `mom_page1` / `dad_page1` = **page 1** read straight through.
- `mom_page2` / `dad_page2` = **page 2** read straight through.

**Read the words exactly as written.** Do not improvise, skip a line, or add
one. A machine check compares your read against the page afterwards and flags a
misread, and a misread ceiling anchor voids the session for everyone.

These are different words from the Part 1 paragraphs on purpose. Do not swap
them around: never read a Part 1 paragraph as a page read, and never read a
page as a take. The tool checks this too -- a take that transcribes to one of
the pages is refused, because then the ceiling and the clone would share
material.

Each page is about 80 words, so expect roughly 35-45 seconds at bedtime pace.
Take your time -- these are not timed.

### Read them off the screen instead of off this page

The two files on disk are the authority. To print them into the terminal:

```powershell
cd $env:USERPROFILE\dev\toybox
Get-Content data\storytime\spike2\pages\page_p1.txt, data\storytime\spike2\pages\page_p2.txt
```

Or open each one in Notepad, which is easier to read from at arm's length:

```powershell
notepad $env:USERPROFILE\dev\toybox\data\storytime\spike2\pages\page_p1.txt
```

```powershell
notepad $env:USERPROFILE\dev\toybox\data\storytime\spike2\pages\page_p2.txt
```

### Page 1 -- read this into `mom_page1` / `dad_page1`

```
The little blue boat had never been past the harbor wall. On the morning of the first warm day, the wind gave her sail a gentle push, and out she went, bobbing over the wrinkled water. A gull landed on her mast and asked where she was going. "I do not know yet," said the boat, "but I would like to find out." So the gull folded his wings, and together they sailed toward the far white edge of the sea.
```

### Page 2 -- read this into `mom_page2` / `dad_page2`

```
By evening the sky turned the color of peaches, and the little boat grew tired. "Do not worry," said the gull. "I know a quiet cove where the water sleeps." He flew ahead, one slow wingbeat at a time, until the harbor lights blinked on behind the hills. The boat drifted in, rocked twice, and let her anchor down into the soft gray sand. Far away, a bell rang once. And the sea, which never sleeps at all, hummed her a song until morning.
```

The two blocks above are copied verbatim from
`data\storytime\spike2\pages\page_p1.txt` and `page_p2.txt`. **If they ever
differ from those files, the files win** -- read from the files.

---

## Part 3 -- the impostor takes (one non-family adult of each gender)

> **This is the part that decides whether the audition is allowed to say yes.**
> One non-family adult of **each** gender, **same phone, same room, same mic
> distance, ideally the same day** as the parents. Three short takes each, about
> ten minutes total.
>
> With it, the run reaches **Tier A** and a yes is on the table. Without it the
> run falls back to a synthetic stranger with your room's tone mixed in
> (**Tier B**, weaker, and a tier that partly depends on a lucky render draw),
> and if even that cannot be matched the run is **Tier C** -- the identity
> control is void and **the answer cannot be yes**, no matter how good the
> voices sound.

**A real ask, and a small one: two other adults, three short takes each, about
ten minutes total, in your house on your phone.**

### Why it exists

The audition has to tell "that sounds like Dad" apart from "that sounds like a
man", so the panel also hears a clone of a **stranger** of the same gender,
built the same way from the same words. If listeners score the stranger low, the
panel is scoring **identity**. If they score the stranger as high as the parent,
the panel is only hearing gender and the parent's score means nothing. **This is
the only control that proves the panel scores identity rather than gender --
without it the audition cannot come back yes.**

It has to be a **real person recorded on your phone in your room**, not a
computer voice: a computer-voice stranger gets rejected on its clean, hiss-free
sound alone, which tells us nothing about whether anyone recognised a voice.

### The ask, exactly

Two adults who are **not** in this family -- one woman, one man:

- same **phone**, same **room**, same mic distance, same settings as the
  parents used;
- **ideally the same day**, at worst the same week;
- the **same three Part 1 paragraphs**, same **22-28 s** target, same
  15-30 s accepted window;
- no page reads -- Part 2 is parents only.

Stems, into the same `data\storytime\raw-recordings\` folder:

```
impostor_female_take1   impostor_female_take2   impostor_female_take3
impostor_male_take1     impostor_male_take2     impostor_male_take3
```

If a helper can only manage one take, a bare `impostor_female.<ext>` /
`impostor_male.<ext>` is accepted as a single-take alias -- but three is better,
for the same reason the parents record three.

Nothing needs configuring: the driver finds these stems on its own, puts them
through the identical capture check, and the audition upgrades itself.

### If they skip it

The run does not stop, it downgrades -- and the tool decides which of the three
levels applies from the **measured** audio, never from a flag:

| What was recorded | Tier | Consequence |
|---|---|---|
| real non-family adult, same room + same phone | **A** | full strength; a yes is available |
| nobody -- the tool instead mixes your room's own background tone into a synthetic stranger until the two match | **B** | acceptable, weaker; a yes is still available |
| nobody, and that tone match cannot be reached | **C** | the identity control is void: the session can still run, but the answer **cannot be yes** |

So skipping Part 3 does not waste the evening -- it makes a yes harder to earn,
and in the worst case impossible.

---

## After you record

- Play each file back once. Listen for clipping, a fan, a dog, a doorbell.
- Check each file's **length** against the table above before handing it over. A
  take over 30 s is the single most likely rejection.
- Copy the files into `data\storytime\raw-recordings\` and tell Claude: ten
  parent files, plus up to six impostor files if Part 3 happened.
- Claude runs a check on each file (length, headroom, room tone). If a take
  fails it gets **re-recorded, never used anyway** -- rendering from a bad
  reference produces a bad verdict that blames the engine for a microphone.
- If you have to redo a page read, redo **both** pages together so they stay
  matched.

Recordings are stored engine-agnostically (raw audio plus this transcript) so
they survive engine swaps and support later A/B auditions.

## What happens next

The operator runs
[`storytime-spike2-run.md`](storytime-spike2-run.md), which renders every clip,
blinds them, and hands the family a listening session. Parents and kids score
the clips without knowing which is which; that scoring decides whether storytime
ships with cloned parent voices or with the stock robot voice.
