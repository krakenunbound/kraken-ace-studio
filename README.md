# Kraken Ace Studio

Kraken Ace Studio is a Windows desktop app for making songs with [ACE Music](https://acemusic.ai). Flash generates the music locally. Studio can also separate stems, transcribe vocals, mix tracks and generate sound effects. Local sound effects are **Powered by Stability AI**.

![Flash template browser showing techno, new wave, bluegrass and ritual folk styles](docs/images/flash-templates.png)

## Windows download

Download the Windows x64 ZIP from [GitHub Releases](https://github.com/krakenunbound/kraken-ace-studio/releases/latest) and extract it to a writable folder. Install Python 3.11 with the Windows Python launcher, then run **Setup ACE Music Flash.bat** to install the local engine and download its models. Open **ACE Studio.exe** from the extracted folder. Keep the bundled Python files and setup scripts beside the executable.

## Build and launch on Windows

Use Windows x64, a supported NVIDIA GPU for Flash, Python 3.11 with the Windows Python launcher, Git, Node.js 22.12 or newer, Rust with the MSVC toolchain, Visual Studio C++ Build Tools and the WebView2 Runtime. See the [Tauri Windows prerequisites](https://v2.tauri.app/start/prerequisites/) for the build toolchain.

1. From the repository folder, build the desktop executable.

   ```powershell
   npm ci
   npm run tauri build -- --no-bundle
   Copy-Item -LiteralPath 'src-tauri/target/release/ace-studio.exe' -Destination 'ACE Studio.exe'
   ```

2. Run **Setup ACE Music Flash.bat**. It installs the Studio sidecar and upstream Flash 0.1.0, then downloads the weights for your GPU. Run setup again to resume an interrupted download.
3. Open **ACE Studio.exe** or **Launch ACE Studio.bat** from this folder. Keep the executable next to the source and installed runtimes.
4. For optional features, follow the [model downloads and licenses](docs/MODELS.md). It lists setup scripts, download locations, access requirements and the separate terms for code and weights.

Use the **UI scale** slider in the header to fit more of the interface on screen. Drag left to shrink the controls and tracks, or click the percentage to return to 100%. Studio remembers your scale across views and restarts.

## Local files

| Item | Location |
| --- | --- |
| Flash program and managed Python | `python/flash/` |
| Flash weights | `models/ace-music-v1-flash/` |
| Titled WAV files and song manifests | `outputs/library/` |
| Flash sessions, scores and inference logs | `outputs/flash-sessions/` |
| Private voice profiles and optional writing settings | `outputs/settings/` |

Studio owns its Flash service and starts it when you generate. Use the memory control to unload it. The app sidecar listens on loopback port 7784. The Flash service uses its own local port. See the [upstream installation guide](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/main/docs/INSTALL.md) for hardware-specific backends.

## Make a song

1. Describe what you want to hear. For example, *Slow coastal soul, brushed drums, tremolo guitar and upright bass. A close-miked alto starts quietly and opens into harmony on the chorus.*
2. For vocals, leave **Instrumental** off. Enter the words to sing, or leave lyrics blank and press **Create song**. With a provider saved and enabled under **Keys → Writing**, Studio writes lyrics from your music description in the selected language, then sends them to Flash with your title, caption and voice selection. You can also supply just the section tags as an outline. A section can include delivery and arrangement cues, such as `[Verse 1 - Soft Alto, Guitar Only]` or `[Chorus - Duet, Full Band]`. Write returning chorus lines again. For a track without vocals, turn **Instrumental** on.
3. Select voice profiles if desired. Studio turns their audible traits into caption text and section cues. Profiles guide the performance. Music description accepts up to 64,000 characters. Flash has a 4,096-character combined input, so Studio reserves space for the sung lyrics and selected voices, then selects phrases from longer descriptions locally. **Preview Flash input** shows the effective caption. The library keeps the full description for editing and reuse.
   The Nordic and Celtic templates supply editable Old Norse or Old Irish starter lines when the lyric field is empty. They draw on [Hávamál, stanza 76](https://heimskringla.no/wiki/H%C3%A1vam%C3%A1l) and [Pangur Bán](https://wikisource.org/wiki/Pangur_B%C3%A1n). Historical pronunciation depends on the model.
4. Let Flash plan the song, or set a duration, BPM, key, or beats per bar. You can ask Flash to write an ABC score or supply one to guide a new performance. Set a seed when you want to reuse the same starting point.
5. Choose **Create song**. Studio saves a 48 kHz stereo WAV, the effective inputs, seed and returned plan. Score-led generations also save the ABC score.

Existing songs can be played and edited in the library. Reusing an older song creates a new Flash performance. The Effects page offers local Stable Audio generation and optional ElevenLabs SFX v3 generation. Both save WAVs to the effects library for use in Studio. Configure ElevenLabs or optional cloud writing assistance in **Keys**.

See the [Flash prompting guide](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/main/docs/PROMPTING.md), the [model card](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash), the [Studio editor guide](docs/STUDIO.md), and [cloud provider settings](docs/api-keys.md).

## Radio, karaoke and stems

Open **Radio** to play your library, a playlist or a workspace. Music from Radio or Library keeps playing while you write or generate a song on Create. Return to the player to pause or change tracks. Auto EQ uses a song’s genre and description to select a ten-band preset. Choose a preset or move a slider to take manual control. EQ affects playback, and your manual settings persist on this machine.

Studio queues local lyric extraction when it saves a new vocal track. Playing an older vocal track in Library or Radio also starts extraction if it has no timed lyrics. Studio matches written lyrics against the recorded vocals, or transcribes the performance when the lyrics are blank. It uses a vocal stem when available and can isolate one with the installed Demucs model. Karaoke starts on the first matched vocal and leaves unmatched lines out. Opening an older track for playback refreshes timings made by earlier versions of Studio. Written lyrics stay editable in the song details. Use **Re-sync lyrics** after correcting the words. On a fresh installation, run **Setup Lyrics Sync.bat** to install WhisperX and the transcription model.

Choose **Extract stems** in a Library song’s menu. Two stems give you vocals and accompaniment. Four stems separate vocals, drums, bass and other instruments. Six stems add individual guitar and piano tracks. Open the results in **Studio** to mix or export them. On a fresh installation, run **Setup Stem Separation.bat** to install Demucs and its models.

## Development

After setup, run `npm run tauri dev` to start Studio in development mode. Run `python/venv/Scripts/python.exe -m unittest discover -s python/tests` for the sidecar tests.

Git excludes installed runtimes, weights, generated media, logs and the local API-key file at `outputs/settings/api-keys.json`. Keep that file private when sharing files outside Git. The source checkout contains the files needed to build the executable.

## Licenses

Kraken Ace Studio's original application code and documentation are available under the [MIT License](LICENSE). This includes the desktop UI, Rust host, Python sidecar, model integration code, setup scripts and tests. Keep the copyright and permission notice with copies or substantial portions of the software.

Third-party libraries, runtimes, inference engines, model weights, tokenizers and alignment models retain their upstream licenses. For example, the Studio adapter for ACE Music is covered by the project's MIT license. The upstream Flash engine uses Apache-2.0, and its weights use the ACE Music v1 Flash Community License. The model guide lists the terms and download source for each feature. [Model downloads and licenses](docs/MODELS.md) · [Third-party notices](NOTICE)

Songs, lyrics, recordings and generated artwork have their own rights and any applicable model or service terms. Publishing a screenshot of Studio grants no additional rights to the media or third-party marks it depicts.
