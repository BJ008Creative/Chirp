# Chirp for Linux

Experimental Ubuntu 24.04 desktop build for amd64. [Windows users can find the original version here](https://github.com/BJ008Creative/Chirp/tree/main).

Download the .deb from [GitHub Releases](https://github.com/BJ008Creative/Chirp/releases) and run this command in the download folder.

```sh
sudo apt install ./Chirp_0.1.0_amd64.deb
```

Open Chirp from Applications or run `chirp` as your normal user. To uninstall, run `sudo apt remove chirp`. The vault in `~/Documents/Chirp Vault` and your model downloads remain in your account.

System recording follows the default output at the start of each session. It needs PulseAudio or PipeWire with PulseAudio compatibility. Use X11 for global shortcuts. Wayland may restrict keyboard shortcuts, clipboard access and window positioning. Enable close to tray only on desktops with an indicator area.

Settings use `$XDG_DATA_HOME/Chirp` or the default `~/.local/share/Chirp`. AI model weights are separate. For optional offline stop phrases, run `python3 scripts/install_kws.py` from this branch with Python 3.12. If the model is unavailable, stop manually.

## Hybrid AI

Open **Settings → AI Models**. Select a provider and a model for each operation and click **Save Preferences**. The selection is read when processing starts, including when a recording stops. Changing it leaves an active job alone. Your shortcuts and tray preferences are separate. The backend stores AI settings in `~/.local/share/Chirp/ai.json`, with no API keys. The application keeps notes and recordings under Documents in Chirp Vault.

| Operation | Groq | Local |
| --- | --- | --- |
| Microphone and system audio | Whisper Large V3 Turbo or Large V3 | Multilingual Faster Whisper Tiny, Base, Small, Medium or Large V3 Turbo |
| Refinement | GPT OSS 20B or 120B | Installed Ollama completion model |
| Magify | GPT OSS 120B or 20B | Independently selected Ollama completion model |

Groq is initially selected. Set `GROQ_API_KEY` in `~/.local/share/Chirp/.env` only for cloud use. Groq transcription sends audio, cloud refinement sends recognized text, and cloud Magify sends the selected source text. Local transcription alone does **not** make later cloud operations private. Select local providers for all three to work offline. No reverse fallback from local to cloud is implemented. Recording-only mode and playback need neither a model nor a key. The local API binds to loopback. AI routes check a desktop header, host and browser origin. This is not authentication against other programs running on your PC.

Under **Local fallback** select a backup independently or turn it off. Missing keys, unavailable models, interrupted responses and provider failures can restart only the failed stage on the configured local model. A cloud operation may already have transmitted its input before failing. The circuit breaker waits 45 seconds after failures and 5 minutes on authentication errors for the affected operation and model. No repeated automatic cloud attempts within a stage. Local errors stay local. Retry a failed audio job from the current session. Refinement failures retain raw speech. Regenerate from Refined Text or Magify without recording again. Previous generated revisions stay in SQLite. Saved generated content is not reprocessed when reopened.

### Install models

* Local Whisper needs CPU INT8 support and enough RAM for the active model. Disk size is not a RAM estimate. Start with Base or Tiny and four threads. The default decoding beam is three, with VAD and automatic language detection. Set a language code such as en or hi to override it. Empty restores automatic detection.
* Under **Manage Local Models**, confirm a Whisper download. Files live under `~/.local/share/Chirp/models/whisper`, separate from Sherpa. The manager uses the Systran and mobiuslabsgmbh Faster Whisper repositories, pins the reported revision, supports partial transfers where HTTP Range works, checks sizes and available LFS SHA-256 values. Ordinary inference never invokes the download path. A partial download can be retried. Test checks model loading and silent inference, not accuracy.
* Install [Ollama for Linux](https://ollama.com/download/linux) if necessary. Start it with its normal local server on 127.0.0.1 port 11434 and refresh. Chirp queries tags and capabilities and skips remote and embedding-only entries. It reuses Ollama storage. Confirming a pull can download GBs. Removal affects other apps. Wait for loaded models to unload before removing. No models are deleted automatically. Available suggestions include Gemma 3 1B/4B, Qwen3 1.7B/4B/8B and Llama 3.2 3B. The list of installed completion models takes precedence.
* Local work uses one heavy inference slot. Whisper is reused until a model switch, local generation or an idle timeout. Ollama has a two-minute keep-alive. Reduce context or choose smaller models if memory is tight. The default backup choices on this build are Base and llama3:latest, not an instruction to download either.

### Reading and generation

After Stop, the decoder publishes genuine segment text, with optional source timing. This is not live microphone recognition. System audio and long WAVs are split into five-minute batches. Absolute offsets follow the recording. The backend polls no simulated tokens. The desktop reads current progress about every 300–450 ms. Streaming previews are separate from completed editable tabs. Clean, Professional, Casual and Custom use the chosen model. Off and Verbatim preserve the raw text. Study, Quick Summary, Revision, Meeting and Custom notes use the Magify model. Optional references use the original timed segments instead of edited text. For long inputs the text pipeline budgets by UTF-8 length, splits at paragraphs or sentence boundaries, and reduces intermediate notes before merging. If reduction cannot converge, use a larger context or shorter input. Exact tokenizer fit and all provider context limits are not guaranteed.

### Build from source

Use the [Linux workflow](.github/workflows/linux.yml) on Ubuntu 24.04 with Rust stable, Node 22 and uv. The workflow builds the Python backend and Tauri desktop, installs the Debian package on a disposable runner and tests it. Run the virtual audio test only on a disposable desktop since the setup changes the default audio sink.
