# Cloud providers

ACE Music v1 Flash generates audio locally. Writing assistance can send the caption, lyrics, or song idea to the selected provider when you invoke a writing action. The local Create form accepts a caption and lyrics directly without a key.

Use **Keys → Writing** to choose a provider, enter its key, check **Enable cloud for writing**, and save the category. On **Create song**, a vocal track with blank lyrics or just section tags uses the selected writer to draft the words from your description. Studio then generates the audio locally with those words. Entering your own lyrics or selecting Instrumental skips this writing call. The separate writing buttons let you review drafts before applying them. The caption describes what the listener hears. Lyrics keep section tags, arrangement cues, and sung lines. Studio applies supplied tempo, key and metre as separate Flash settings.

Keys and preferences live under `outputs/settings/`. For the available song controls, see the [Studio guide](../README.md#make-a-song).

## ElevenLabs sound effects

Create a key with Sound Effects access in your [ElevenLabs developer account](https://elevenlabs.io/app/developers/api-keys). In Studio, open **Keys → Sound effects**, paste the key, enable cloud sound effects, and save the category. Select **ElevenLabs** on the Effects page to generate with SFX v3 using your account credits. The resulting WAV appears in the same local library as your Stable Audio effects.

ElevenLabs also provides this optional CLI setup instruction for developers:

> Add ElevenLabs to my project: run `npx -y @elevenlabs/cli@latest onboard init` and follow what it prints.

The desktop app uses the saved API key directly.
