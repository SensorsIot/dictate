# dictate

**Hold a key, speak, release — what you said appears where you were typing.**

Not a transcript of what you said. What you *meant*: the "ähm" and the false start
removed, the punctuation added, your own vocabulary spelled correctly. German and
English, including both in the same sentence.

Nothing is saved. No audio file, no transcript, no history on disk.

```
Hold the hotkey ─▶ speak ─▶ release ─▶ ~1.5 s ─▶ text is typed at your caret
```

## How it works

Three stages, and dictate is mostly the glue between them.

1. **Listen.** The moment you press the key, dictate remembers *which window you
   were in* and starts recording. That memory matters more than it sounds —
   see below.
2. **Transcribe.** On release the audio goes to [ElevenLabs
   Scribe](https://elevenlabs.io/speech-to-text), which returns it verbatim:
   fillers, false starts, no punctuation. (Or, configurably, to
   [Infomaniak](https://www.infomaniak.com/en/hosting/ai-services)'s Whisper,
   hosted in Switzerland.)
3. **Clean up.** That transcript goes to [Claude Haiku
   4.5](https://www.anthropic.com/claude) with your personal vocabulary and the
   name of the app you're typing into. It fixes the transcript. It is explicitly
   forbidden to translate it, answer it, or improve on what you meant.
   Infomaniak can do this step too.

Then the text is typed into the window from step 1, one keystroke at a time, as
though you had typed it.

### The parts that exist because dictation goes wrong

Most of dictate is not the happy path.

- **It types into the window you *started* in.** If you alt-tab while it's
  thinking, the text goes to the clipboard and tells you — rather than appearing
  in whatever is now in front, which might be a different chat or a shell prompt.
- **It never types a newline into a terminal.** Enter in a shell runs the line.
  Line breaks are collapsed to spaces for console windows, structurally, not by
  asking the model nicely.
- **If cleanup fails, you get the raw transcript.** A scruffy sentence beats a
  lost one.
- **If the microphone produced silence, it says so** — instead of uploading
  three seconds of zeroes and reporting that nothing was recognised, which blames
  the speech model for a gain knob.
- **Every utterance also goes on the clipboard**, so one that lands in the wrong
  place is one Ctrl+V from the right one.

## Install

On a Mac: download `dictate-macos.zip` from the release, move `dictate.app` to
Applications and open it — it asks for the keys and the permissions it needs,
and the hotkey is Right Command. The rest of this section is Windows.

1. Download `dictate.exe` from the
   [latest release](https://github.com/SensorsIot/dictate/releases/latest). It is
   one file with nothing to install. Windows SmartScreen will warn about an
   unsigned executable: *More info → Run anyway*.
2. Store your API keys (they go into Windows Credential Manager, encrypted under
   your account, never into a file):

   ```
   dictate.exe --auth
   ```

   You need an **ElevenLabs** key. An **Anthropic** key is optional — without it
   you get dictation without cleanup. If you switch either step to Infomaniak
   (see *Configure* below), one Infomaniak token replaces them.
3. Run it. It lives in the tray. To start it at login, right-click the tray
   icon and tick **Start with Windows**.

**Don't run it as administrator.** It will appear to work and then silently fail
to type into ordinary applications — Windows does not let an elevated process
send keystrokes to unelevated windows.

Full instructions, settings and troubleshooting:
**[the user manual](docs/UserDocumentation/Manual.md)**.

## Configure

Settings live in `config.json`: `%APPDATA%\dictate\` on Windows,
`~/Library/Application Support/dictate/` on a Mac. A missing file means the
defaults. Edit it, restart dictate, and use **Re-enter API keys…** in the
tray or menu-bar menu if you switched provider.

### Speech-to-text and cleanup

The two steps can be mixed. Local Whisper also supports speech-to-text entirely
on your computer; cleanup can be disabled for fully local use.

| | Speech-to-text | Cleanup (LLM) | Key |
|---|---|---|---|
| **Default** | ElevenLabs Scribe (`scribe_v2`) | Anthropic Claude Haiku 4.5 | One ElevenLabs key, one Anthropic key |
| **Swiss** | Infomaniak Whisper (`whisper`) | Infomaniak Gemma 4 31B | One Infomaniak token for both |
| **Local** | Whisper (`turbo`, configurable) | Disabled with `CleanupProvider: None` | No API keys; optional local runtime required |

Default: fastest, under 1 s to transcribe, and the best on German and English
mixed in one sentence. You don't need a `config.json` for it.

```json
{
  "TranscriptionProvider": "ElevenLabs",
  "CleanupProvider": "Anthropic"
}
```

Swiss: audio and text are processed in Switzerland. Transcription takes about
3–4 s, because Infomaniak's speech-to-text runs as a queued job.

```json
{
  "TranscriptionProvider": "Infomaniak",
  "CleanupProvider": "Infomaniak"
}
```

`TranscriptionModel` and `CleanupModel` override the model names.

For local speech-to-text, select the model in the same `config.json`:

```json
{
  "TranscriptionProvider": "LocalWhisper",
  "TranscriptionModel": "turbo",
  "CleanupProvider": "None",
  "Language": "Auto"
}
```

Models include `tiny`, `base`, `small`, `medium`, `large-v1`, `large-v2`,
`large-v3`, and `turbo`; the first four also have English-only `.en` variants.
The separately started service reads this configuration and keeps the selected
model loaded. Restart it and dictate after changing models. See
[local Whisper setup](docs/UserDocumentation/Manual.md#7-local-whisper-speech-to-text)
for installation, GPU requirements, and startup commands.

On a Mac with Apple Silicon, a second service runs NVIDIA's Parakeet model
(`parakeet-tdt-0.6b-v3`) instead of Whisper and answers in a fraction of a
second. One Mac can serve several PCs through an SSH tunnel; see
[Parakeet on a Mac](docs/UserDocumentation/Manual.md#parakeet-on-a-mac) and
[Share one Mac service with other PCs](docs/UserDocumentation/Manual.md#share-one-mac-service-with-other-pcs).

For another Windows PC or laptop, use the
[general installation guide](docs/UserDocumentation/Windows-Installation.md)
and [Windows installer](local-whisper/install-windows.ps1). It supports CPU/GPU
selection, model downloads, backups and optional login startup. An optional
[HP laptop profile](local-whisper/install-hp-laptop.ps1) chooses CPU `small`
and Caps Lock; it calls the same installer. No Rust build is needed on the PC
being installed.

### The start key

| | Key | What a quick tap does |
|---|---|---|
| **Default** | Right Windows (Right Command on a Mac) | Nothing; the key is swallowed so the Start menu stays shut |
| **Laptop** | Caps Lock, on the left of every keyboard | Still toggles Caps Lock; only a hold of 300 ms or more dictates |

Default, for keyboards that have a right Windows key:

```json
{
  "HotkeyVirtualKey": 92,
  "SuppressHotkey": true
}
```

Laptop, for keyboards without one (Windows only):

```json
{
  "HotkeyVirtualKey": 20,
  "SuppressHotkey": true,
  "ShortPressPassesThrough": true
}
```

On a Mac the key codes are the Windows ones, so one `config.json` means the
same physical key on both systems. The Mac never swallows the hotkey, and
Caps Lock does not work there: macOS reports when it toggles, not how long it
is held.

| Keyboard on the Mac | Key | `HotkeyVirtualKey` |
|---|---|---|
| **Mac keyboard** | Right Command (the default) | `92` |
| **Windows keyboard with a right Windows key** | Right Windows, which the Mac reads as Right Command (the default) | `92` |
| **Windows keyboard without one** | Right Ctrl | `163` |
| | or Pause, which the Mac reads as F15 | `126` |

```json
{
  "HotkeyVirtualKey": 163
}
```

Not AltGr: on a Mac it is the right Option key, which types `@`, `#` and `|`
on a Swiss layout. The Menu key is not supported as a hotkey.

The [manual](docs/UserDocumentation/Manual.md#choosing-the-hotkey) lists the
other keys and why most of them are a bad idea.

## Built with

Rust, shipped as one ~4 MB `win-x64` executable with nothing to install (about
22 MB of memory while running), and as a signed, notarized `dictate.app` for
Apple Silicon and Intel Macs.

| Piece | What |
|---|---|
| `dictate-core` | Platform-free: the pipeline, prompt, sanitisation, degradation rules, config. Unit-tested on Linux in CI. |
| `dictate-windows` | Every Win32 call, through [`windows-sys`](https://crates.io/crates/windows-sys): `WH_KEYBOARD_LL` hook, winmm capture, `SendInput`, Credential Manager, tray and overlay. |
| `dictate-macos` | Every macOS call: CoreGraphics event tap, CoreAudio capture, synthetic typing, menu-bar item, Keychain. |
| [`reqwest`](https://crates.io/crates/reqwest) | The two HTTPS calls, to the transcription and cleanup providers (ElevenLabs and Anthropic, or Infomaniak) |

The split is deliberate: it keeps the whole testable half runnable on a Linux CI
runner, and CI compiling `dictate-core` on ubuntu is what enforces it staying
that way.

## Changing it

You do not need Rust installed. Push a branch or open a pull request, and
GitHub Actions compiles it, runs the tests on Linux and Windows, and attaches
a ready `dictate.exe` to the run (*Actions → the run → Artifacts →
dictate-exe*). Download it, quit the running dictate from its tray menu, and
start the new one. Settings and stored keys stay where they are.

Before changing behaviour, read the [functional specification](docs/Functionality/dictate_FSD.md):
the rules that matter most (no newline into a terminal, text only into the
window you started in, raw transcript when cleanup fails) are specified there
and pinned by tests. [How it is built](docs/Harness/00-Overview.md) covers the
rest.

## Documentation

| | |
|---|---|
| [What it must do](docs/Functionality/dictate_FSD.md) | Functional specification, state model, verification contracts, and the reasons behind the design |
| [How it is built](docs/Harness/00-Overview.md) | Build rules, seams, testing standard |
| [How to run it](docs/UserDocumentation/Manual.md) | Install, use, configure, recover |
| [What is verified](testing/test-plan.yaml) | Every test, its tier, and what it last produced |

## Status

Working and in daily use. Automated Rust and Python tests cover the pipeline,
local service and installer configuration. Latency, memory behaviour and
delivery paths are measured on real hardware.

Honest about what that does *not* cover: the desktop-tier tests are run by hand,
because a hotkey, a microphone and a foreground window are things no CI runner
has. [`testing/test-plan.yaml`](testing/test-plan.yaml) says exactly which
requirements are discharged by measurement and which are still only designed.

## Licence

[MIT](LICENSE).
