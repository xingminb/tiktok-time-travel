# Background music: make it in the Gemini web app

The game plays every audio file in `game/assets/resources/music/<era>/` in shuffled order. The
same prompts live in `content/eras/1940s.yaml`, which `python -m ttt music` uses through the
API. This page is the manual version.

## Steps

1. Open https://gemini.google.com and start a **new chat** for each track.
2. Paste the **context** below, then one **track prompt** in the same message.
3. Listen. If it has singing, or sounds modern, say: *"Again, instrumental only, older 1940s
   recording sound."*
4. Download it as **audio** (MP3), not as a video.
5. Save it as `game/assets/resources/music/1940s/<track>.mp3`, for example `swing.mp3`.
   Create the folder the first time. The names don't matter to the game; any `.mp3`, `.ogg`,
   `.wav` or `.m4a` in that folder plays.
6. Switch back to Cocos Creator so it imports the files, then press Play. The music starts on
   your first click in the game.

Two to four tracks is plenty. 30-second clips are fine: the game plays the tracks one after
another and starts over.

## Context (paste first, every time)

```
Make background music for a mobile puzzle game. The player looks at black-and-white photos
of 1940s America and finds modern objects that don't belong. The music must feel like
authentic American popular music from 1940-1950, as if played from a 78 rpm record:
warm mono sound, soft vinyl crackle, natural room reverb. Light, cheerful and not
distracting, so it works as looping background music while the player concentrates.
Instrumental only, no vocals, no lyrics. Original music: don't imitate a specific song or
artist. Make it as long as you can.
```

## Track prompts (one per chat)

**swing**
```
Upbeat big band swing at 160 BPM in B-flat major: muted trumpets, a saxophone section
playing the melody, walking upright bass, brushed drums, stride piano fills.
```

**boogie**
```
Playful boogie-woogie piano with a small jump-blues combo at 140 BPM in F major: rolling
left-hand piano bass, honking tenor sax riffs, swinging drums.
```

**ballad**
```
Relaxed late-1940s crooner-style ballad arrangement at 76 BPM in E-flat major: lush string
section, clarinet melody, gentle celesta and soft guitar chords.
```

**jive**
```
Bright 1950-style jazzy pop dance tune at 128 BPM in C major: Hammond organ melody,
clarinet and muted trumpet answering each other, bouncy upright bass, light drums.
```

## Check before keeping a track

- No singing or spoken words.
- Sounds old: no synths, electric bass, rock drums or modern effects.
- Not too loud or busy. The in-game volume is 0.45 by default; change it with
  *Music Volume* on the Canvas's Game component.
