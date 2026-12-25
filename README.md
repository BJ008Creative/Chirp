# Chirp

## Download Chirp 0.1.0

| Platform | Installer | How to install |
| --- | --- | --- |
| Windows x64 | [Download for Windows (.exe)](https://github.com/BJ008Creative/Chirp/releases/download/v0.1.0/Chirp_0.1.0_x64-setup.exe) | Run the installer. This build is unsigned. |
| Linux · Ubuntu 24.04 amd64 (experimental) | [Download for Linux (.deb)](https://github.com/BJ008Creative/Chirp/releases/download/v0.1.0/Chirp_0.1.0_amd64.deb) | In the download folder, run `sudo apt install ./Chirp_0.1.0_amd64.deb`. |

AI model weights are separate downloads. See the [Linux setup guide and source](https://github.com/BJ008Creative/Chirp/tree/linux#readme) for audio requirements, shortcuts and model setup. The instructions below cover Windows.

## Hybrid AI

Open **Settings → AI Models**. Select a provider and a model for each operation and click **Save Preferences**. The selection is read when processing starts, including when a recording stops. Changing it leaves an active job alone. Your shortcuts and tray preferences are separate. The backend stores AI settings in `%LOCALAPPDATA%\Chirp\ai.json`, with no API keys. The application keeps notes and recordings under Documents in Chirp Vault.

| Operation | Groq | Local |
| --- | --- | --- |
| Microphone and system audio | Whisper Large V3 Turbo or Large V3 | Multilingual Faster Whisper Tiny, Base, Small, Medium or Large V3 Turbo |
| Refinement | GPT OSS 20B or 120B | Installed Ollama completion model |
| Magify | GPT OSS 120B or 20B | Independently selected Ollama completion model |

Groq is initially selected. Set `GROQ_API_KEY` in `%LOCALAPPDATA%\Chirp\.env` only for cloud use. Groq transcription sends audio, cloud refinement sends recognized text, and cloud Magify sends the selected source text. Local transcription alone does **not** make later cloud operations private. Select local providers for all three to work offline. No reverse fallback from local to cloud is implemented. Recording-only mode and playback need neither a model nor a key. The local API binds to loopback. AI routes check a desktop header, host and browser origin. This is not authentication against other programs running on your PC.

Under **Local fallback** select a backup independently or turn it off. Missing keys, unavailable models, interrupted responses and provider failures can restart only the failed stage on the configured local model. A cloud operation may already have transmitted its input before failing. The circuit breaker waits 45 seconds after failures and 5 minutes on authentication errors for the affected operation and model. No repeated automatic cloud attempts within a stage. Local errors stay local. Retry a failed audio job from the current session. Refinement failures retain raw speech. Regenerate from Refined Text or Magify without recording again. Previous generated revisions stay in SQLite. Saved generated content is not reprocessed when reopened.

### Install models

* Windows x64, WebView2, CPU INT8 support and free RAM for the active model are needed. This build was tested on a 16 GB Intel laptop. Disk size is not a RAM estimate. Start with Base or Tiny and four threads. The default decoding beam is three, with VAD and automatic language detection. Set a language code such as en or hi to override it. Empty restores automatic detection.
* Under **Manage Local Models**, confirm a Whisper download. Files live under `%LOCALAPPDATA%\Chirp\models\whisper`, separate from Sherpa. The manager uses the Systran and mobiuslabsgmbh Faster Whisper repositories, pins the reported revision, supports partial transfers where HTTP Range works, checks sizes and available LFS SHA-256 values. Ordinary inference never invokes the download path. A partial download can be retried. Test checks model loading and silent inference, not accuracy.
* Install [Ollama for Windows](https://ollama.com/download/windows) if necessary. Start it with its normal local server on 127.0.0.1 port 11434 and refresh. Chirp queries tags and capabilities and skips remote and embedding-only entries. It reuses Ollama storage. Confirming a pull can download GBs. Removal affects other apps. Wait for loaded models to unload before removing. No models are deleted automatically. Available suggestions include Gemma 3 1B/4B, Qwen3 1.7B/4B/8B and Llama 3.2 3B. The list of installed completion models takes precedence.
* Local work uses one heavy inference slot. Whisper is reused until a model switch, local generation or an idle timeout. Ollama has a two-minute keep-alive. Reduce context or choose smaller models if memory is tight. The default backup choices on this build are Base and llama3:latest, not an instruction to download either.

### Reading and generation

After Stop, the decoder publishes genuine segment text, with optional source timing. This is not live microphone recognition. System audio and long WAVs are split into five-minute batches. Absolute offsets follow the recording. The backend polls no simulated tokens. The desktop reads current progress about every 300–450 ms. Streaming previews are separate from completed editable tabs. Clean, Professional, Casual and Custom use the chosen model. Off and Verbatim preserve the raw text. Study, Quick Summary, Revision, Meeting and Custom notes use the Magify model. Optional references use the original timed segments instead of edited text. For long inputs the text pipeline budgets by UTF-8 length, splits at paragraphs or sentence boundaries, and reduces intermediate notes before merging. If reduction cannot converge, use a larger context or shorter input. Exact tokenizer fit and all provider context limits are not guaranteed.

### Build and check

In Windows PowerShell with Rust MSVC, Windows SDK, Node, uv and Python 3.12 installed, run from the repository root. Install the separate Sherpa assets described below for the packaging check.

```powershell
uv sync --extra kws
$env:PYTHONPATH="src"
.venv\Scripts\python.exe -m unittest discover -s tests
.\scripts\package-windows.ps1
```

On a locked editable install, use `uv sync --no-install-project --inexact --extra kws` with PYTHONPATH set. Do not reuse the frozen backend after Python changes. The script runs PyInstaller outside OneDrive, checks INT8, VAD, Sherpa, HTTP health and Tiny if installed, stages only the runtime, runs Cargo checks and invokes the Tauri release build. The installer contains the small Silero VAD asset, not Whisper or Ollama weights. Quit running test releases before rebuilding. The NSIS installer is under `%LOCALAPPDATA%\Chirp\cargo-target\release\bundle\nsis`. Install speech and language models separately on other machines.

### Reproduce measurements

```powershell
.venv\Scripts\python.exe scripts/benchmark_ai.py --audio C:\samples\dictation.wav C:\samples\lecture.wav
.venv\Scripts\python.exe scripts/benchmark_ai.py --model llama3:latest
.venv\Scripts\python.exe scripts/benchmark_ai.py
$env:CHIRP_TEST_LOCAL="1"
.venv\Scripts\python.exe -m unittest discover -s tests -p test_hybrid.py
```

Use PCM WAV and a matching UTF-8 .txt reference or a trans.txt manifest for WER. Use short samples within upload limits. Only adding `--groq` to the audio command opts into uploading benchmark audio and using cloud quota. Without audio, the script compares installed local completion models on a fixed synthetic note and prints generated text for manual review. No automatic pulls. The real integration test needs Tiny, the Sherpa sample and llama3:latest. See [measurements, limitations and verification](ROADMAP.md).

## Offline stop phrases

The existing three-dot menu sets the optional English stop phrase for **Start and save recording**. Leave it blank for manual stop. Keyword spotting uses the same 16 kHz mono float32 blocks as the WAV recorder. It runs on the CPU and makes no network requests during detection.

## Set up the Windows backend and offline stop phrases from source

Run from the repository root in PowerShell. The first two commands need internet access on a fresh installation.

```powershell
uv sync --extra kws
uv run --extra kws python scripts/install_kws.py
uv run --extra kws uvicorn chirp.api:app --host 127.0.0.1 --port 8765
```

Keep the extra enabled when running uv so that it retains the optional packages. If another process has the editable Chirp package locked, stop that process first. You can also use `uv sync --extra kws --inexact --no-install-project` in an existing editable installation.

[The official model archive](https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2) contains the [English Zipformer GigaSpeech 3.3M model](https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html), SentencePiece tokenizer and sample audio. The installer checks a pinned SHA-256 before extraction. The default directory is `%LOCALAPPDATA%\Chirp\models\sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01`. Other platforms default to ~/.cache/Chirp/models under the same model name. For offline installation, copy the extracted directory from another machine and set CHIRP_KWS_MODEL to its absolute path.

## Configuration

Set environment variables before starting the backend. For example, `$env:CHIRP_KWS_ENGINE = "windows"` forces the original recognizer.

| Variable | Default | Effect |
| --- | --- | --- |
| CHIRP_KWS_ENGINE | auto | Try sherpa, then Windows System.Speech. Use sherpa or windows to require one engine. |
| CHIRP_KWS_MODEL | directory above | Directory containing tokens.txt, bpe.model and the encoder, decoder and joiner |
| CHIRP_KWS_THRESHOLD | 0.25 | Confidence threshold, 0 to 1. Increasing it can reduce false stops and increase misses. |
| CHIRP_KWS_SCORE | 1.0 | Positive keyword boost. A larger value makes the detector more eager. |
| CHIRP_KWS_BLANKS | 1 | Nonnegative trailing blank count. More blanks can delay detection. |
| CHIRP_SPEECH_CONFIDENCE | 0.52 | Minimum System.Speech confidence, 0 to 1 |

The first phrase loads INT8, with FP32 as a backup. A cached spotter and tokenizer serve subsequent sessions. Each session has its own stream and uppercase English BPE tokens. Try distinct multiword phrases, spell out numbers and avoid symbols. A match can occur without waiting for a full sentence. Windows fallback needs Windows PowerShell and a compatible installed speech language. If both fail or the queue fills, the status warning tells you to stop manually. Switching after a runtime error may miss speech that has already been consumed.

## Test and benchmark

```powershell
uv run --extra kws python -m unittest discover -s tests -v
uv run --extra kws python scripts/benchmark_kws.py --output "$env:LOCALAPPDATA\Chirp\benchmark"
```

The real-model test skips when the sample bundle is missing. The default comparison needs Windows speech synthesis and recognition. It first writes eight synthetic WAVs, then replays those files and two supplied human recordings with matching and unrelated keywords. No microphone is opened. Each engine runs in a fresh Python process, with a new listener per trial. Audio arrives in 20 ms blocks until detection or three seconds of trailing silence. The first trial includes cold startup. The benchmark disables cross-engine fallback so failures cannot be counted as another engine's detections.

To use your own audio, pass `--manifest path/to/cases.json`. Each WAV must be 16 kHz mono PCM16. Relative paths resolve against the manifest directory.

```json
[
  {"wav":"positive.wav","keyword":"stop recording","positive":true,"start_s":1.1,"end_s":2.0},
  {"wav":"negative.wav","keyword":"stop recording","positive":false}
]
```

Use one target per positive trial. Optional start_s identifies premature stops. Optional end_s is the spoken phrase end in seconds. Latency is the callback time minus end_s. For synthesized positives, the last sample above 0.003 amplitude estimates the end. Human samples lack precise timings and only contribute to detection counts. Each negative trial can produce at most one false activation. Results are per trial, not false activations per hour.

Reports are saved as sherpa.json and windows.json. CPU is sampled process-tree CPU time divided by wall time (100% = one core). Peak memory sums resident working sets across the engine process and its children at 50 ms intervals. Shared pages can be counted twice and short peaks can be missed. Both metrics include Python, library startup and replay overhead. Neither includes the separate monitoring process.

## Local validation

One Windows run with sherpa-onnx 2.0.4, the English INT8 files, default thresholds, eight synthesized clips and two human clips tested twice produced the following observations.

| Engine | Median latency (4 timed positives) | First timed hit | CPU | Peak RSS | Misses | False activations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| sherpa-onnx | 439 ms | 2,865 ms | 12.37% | 98.1 MiB | 0/6 | 0/6 |
| System.Speech | 619 ms | 638 ms | 26.31% | 209.7 MiB | 0/6 | 0/6 |

The first timed hit includes startup. The following three sherpa hits took 392–461 ms. These small-sample results do not predict live microphone accuracy, accent coverage, performance in noise or long-duration false activation rates.
