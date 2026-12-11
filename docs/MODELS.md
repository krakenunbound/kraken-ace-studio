# Model downloads and licenses

Kraken ACE Studio runs [ACE Music](https://acemusic.ai) locally. Install Flash to create music. Effects, lyric synchronization, stems and cover art have separate dependencies. Run setup scripts from the Studio folder on Windows. Checkpoints, tokenizers downloaded with them, account credentials and generated media belong on the user's machine.

| Feature | What to install | Local destination |
| --- | --- | --- |
| Songs | Run `Setup ACE Music Flash.bat` | `models/ace-music-v1-flash/` |
| Stable Audio effects | Accept the model terms, then run `Setup Sound Effects.bat` | `models/sound_effects/stable-audio-3-small-sfx/` |
| Lyric extraction and timing | Run `Setup Lyrics Sync.bat`. Language alignment downloads on first use. | `models/lyrics/` |
| Stem separation | Run `Setup Stem Separation.bat` | `models/stems/` |
| Local cover art | Run `Setup Cover Art.bat` and obtain Juggernaut Aftermath below | `models/cover_art/juggernaut_aftermath.safetensors` |

The [Studio MIT license](../LICENSE) covers the project's own integration code and setup scripts. The terms below apply to the components those scripts install and to the hosted services Studio can call. A component identified as MIT carries its own upstream copyright notice.

## Songs and vocal direction

Setup installs the upstream Windows CLI and its managed runtime. The CLI chooses a supported precision and fetches a looped language model with its tokenizer, chat template and recurrent weights, the diffusion transformer with its own text tokenizer, and the audio decoder. Keep the directory layout produced by the downloader. Voice profiles supply written vocal directions to Flash. They require no separate voice checkpoint. [Flash v0.1.0 release](https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/tag/v0.1.0) · [Official weights and model card](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash)

The Flash **inference source is Apache-2.0**. The **Flash weights and model derivatives are under the ACE Music v1 Flash Community License**. Its third-party notices identify the Qwen3.5-2B-Base component under Apache-2.0. The Flash agreement governs the released composite model. [Source license](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.1.0/LICENSE) · [Weight license, acceptable-use policy and third-party notices](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/main/LICENSE) · [Qwen model card](https://huggingface.co/Qwen/Qwen3.5-2B-Base)

For public integrations, section 3 requires a visible link labelled **ACE Music** on the music creation or playback screen, on an About or credits page if present, and on the main listing or README. Redistributing weights adds license-copy, notice and modification-marking requirements. Section 5 requires downstream terms and compliance with the acceptable-use policy. ACE Music claims no rights in generated outputs. Users remain responsible for third-party rights. [Community License, sections 3, 5 and 6](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/main/LICENSE)

Commercial operators should check section 4 before deployment. Crossing **US$500,000** in gross revenue over the preceding twelve months triggers a 30-day notice obligation and a 90-day transition for existing uses. The calculation includes affiliates and, in certain deployments, a business client. Offering music generation as a service requires separate written permission at any revenue unless a listed exception applies. Those exceptions cover ancillary generation in another product, operator-directed delivery of finished outputs, and qualifying free research or demonstration services. [Commercial terms](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/main/LICENSE)

## Local sound effects

**Powered by Stability AI.** Studio uses Stable Audio 3 Small SFX on the CPU. Request access on the model card and accept the provider's terms. Run **Setup Sound Effects.bat** to install the CPU runtime and fetch the pinned snapshot, including its T5Gemma encoder. If prompted for access, sign in using `python/sfx_runtime/Scripts/hf.exe auth login` with the approved account and run setup again. [Model card and access request](https://huggingface.co/stabilityai/stable-audio-3-small-sfx) · [Expected file layout](https://huggingface.co/stabilityai/stable-audio-3-small-sfx/tree/main)

The pinned **inference code is MIT**. The **audio weights use the Stability AI Community License**. Section III requires commercial users to register and sets a US$1 million annual revenue threshold, including affiliates, with an exception for certain integrated end users. Above that threshold, covered operators need a separate license. Section IV sets obligations for products or services that use the model, including the agreement, attribution notice and product credit. The **T5Gemma encoder has separate Google Gemma terms** and prohibited-use conditions. [Pinned source license](https://github.com/Stability-AI/stable-audio-3/blob/a0b57f5483c4588f827f3552b7d5c6ca2a9687be/LICENSE) · [Audio weight license](https://huggingface.co/stabilityai/stable-audio-3-small-sfx/blob/main/LICENSE.md) · [Commercial registration](https://stability.ai/community-license) · [Gemma terms](https://ai.google.dev/gemma/terms) · [Gemma prohibited uses](https://ai.google.dev/gemma/prohibited_use_policy)

## Lyric extraction and karaoke timing

Setup installs WhisperX **3.8.6** and the CTranslate2 conversion of OpenAI Whisper **large-v3-turbo** at revision `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf`. The transcription checkpoint goes in `models/lyrics/large-v3-turbo/`. WhisperX code uses BSD-2-Clause. OpenAI releases Whisper code and weights under MIT, and the conversion card also declares MIT. The worker uses Silero voice activity detection, released under MIT. [WhisperX release license](https://github.com/m-bain/whisperX/blob/v3.8.6/LICENSE) · [Pinned converted checkpoint](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/tree/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf) · [OpenAI Whisper license](https://github.com/openai/whisper#license) · [Silero VAD license](https://github.com/snakers4/silero-vad#license)

Word timing uses a second, language-specific acoustic model. Allow internet access on first use for each language. Studio keeps the Torch and Hugging Face caches under `models/lyrics/torch/` and `models/lyrics/huggingface/`. English uses TorchAudio's MIT-licensed wav2vec 2.0 ASR Base 960h. The default French, German, Spanish and Italian VoxPopuli aligners use **CC BY-NC 4.0**, which restricts commercial use. For other languages, look up the exact repository in WhisperX's mapping and check its weight license before using it commercially. [Pinned language mapping](https://github.com/m-bain/whisperX/blob/v3.8.6/whisperx/alignment.py) · [TorchAudio bundle definitions and licenses](https://github.com/pytorch/audio/blob/v2.8.0/src/torchaudio/pipelines/_wav2vec2/impl.py) · [VoxPopuli terms](https://github.com/facebookresearch/voxpopuli#license)

## Stem separation

Setup installs Demucs **4.1.0** and verifies both official checkpoints by SHA-256. `htdemucs` provides vocals, drums, bass and other, or a two-part vocals and accompaniment split. `htdemucs_6s` also estimates guitar and piano. The installer places the matching YAML descriptions beside the checkpoints. [Demucs project and model descriptions](https://github.com/adefossez/demucs) · [Four-source checkpoint](https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th) · [Six-source checkpoint](https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/5c90dfd2-34c22ccb.th)

The **Demucs code is MIT**. The maintainer describes the **weights' licensing as unclear**, specifically flagging possible non-commercial restrictions on the six-source model. The project does not provide an unqualified commercial grant for those weights. Obtain clarification from the rights holder before a commercial deployment that relies on them. [Maintainer's licensing statement](https://github.com/adefossez/demucs#license)

## Local cover art

Run **Setup Cover Art.bat** to install the GPU renderer and download the SD 1.5 tokenizer and pipeline configuration to `models/cover_art/sd15-config/`. Get **Juggernaut Aftermath** by **KandooAI** from the Aftermath version of the official listing (version ID `127207`). Save the checkpoint as `models/cover_art/juggernaut_aftermath.safetensors`. The renderer uses a CUDA-enabled PyTorch environment, Diffusers, Transformers, Pillow, the SD 1.5 inference configuration and locally cached pipeline/tokenizer assets. It loads assets offline at render time. [Aftermath checkpoint and creator permissions](https://civitai.com/models/46422/juggernaut?modelVersionId=127207) · [SD 1.5 pipeline configs and tokenizer](https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5/tree/main)

This is a community checkpoint based on Stable Diffusion 1.5. The base uses **CreativeML Open RAIL-M**, which includes use restrictions. The creator's listing requires credit and lists permissions for selling generated images. Check the current version-specific permissions for any intended use or redistribution of the checkpoint. [Base license](https://github.com/CompVis/stable-diffusion/blob/main/LICENSE) · [Creator's published permissions](https://civitai.com/api/v1/models/46422)

## Optional online providers

ElevenLabs effects send the effect description and generation parameters to the ElevenLabs Sound Effects API using `eleven_text_to_sound_v3`. The selected account's terms and plan apply. Text assistance can send song descriptions or lyrics to the selected provider (Gemini, OpenAI, Anthropic, Groq, xAI or NVIDIA) using the user's key. These integrations use hosted models. Add credentials through the application's Keys panel. [ElevenLabs Sound Effects API](https://elevenlabs.io/docs/api-reference/text-to-sound-effects/convert) · [ElevenLabs terms](https://elevenlabs.io/terms-of-use) · [Gemini API terms](https://ai.google.dev/gemini-api/terms) · [Studio key setup](api-keys.md)

Copies of the [ACE Music agreement](licenses/ACE-Music-V1-Flash.txt), [Stability AI agreement](licenses/Stability-AI-Community.md) and [Gemma terms](licenses/Gemma.md) are included with the [third-party notices](../NOTICE).
