# Hybrid desktop release

See [setup and packaging](README.md) for provider choices, installation, privacy and rebuild steps. Chirp uses independent job snapshots for Whisper, cleanup and Magify. Defaults stay cloud-first. Local selections never retry through Groq. All timing results below are observations on this machine, not estimates for other hardware.

## Speech measurements

One English WAV from the installed Sherpa test fixtures, 0.wav, about 6.6 seconds. CPU INT8, four threads, beam three, automatic language detection and VAD. One initial load followed by a repeat in the same process. OS disk cache was not cleared. WER compares case-normalized words after punctuation removal. All six decodes matched the reference. The first published segment arrived at the end of this single-segment sample. Frontend polling and paint latency were not timed.

| Model | Files MB | Load s | First run s | Warm s | Warm RTF | Peak RSS MiB cold / warm | Peak CPU % cold / warm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Tiny | 78.2 | 1.89 | 8.30 | 3.45 | 0.52 | 291 / 323 | 406 / 382 |
| Base | 147.9 | 4.75 | 8.25 | 3.06 | 0.46 | 404 / 405 | 401 / 406 |
| Small | 486.2 | 3.36 | 13.80 | 13.44 | 2.03 | 735 / 654 | 425 / 400 |

CPU is sampled process usage, where 100% represents one logical core. RSS includes Python and loaded libraries. Base is the first trial choice for speed here. Tiny used less memory. Small remains available for testing on harder material. These samples cannot rank multilingual accuracy. No cloud audio, accent, code-switching or lecture comparisons were run.

## Local LLM measurements

All four installed completion tags were attempted with the same synthetic meeting text and the same Clean and Study prompts. The initial run used Ollama's default thread allocation before the final CPU and output caps. The custom course model and Qwen3 8B advertised the same model ID, so the second load is not a cold start. The first run's memory sampler missed the separate llama-server process. Its CPU and memory results are invalid and omitted. The current script includes that process. Approximate output throughput is evaluation count divided by time after the first visible token.

| Tag | Operation | Reported load s | First text s | Total s | Tokens/s |
| --- | --- | ---: | ---: | ---: | ---: |
| course-llm:latest | Clean | 50.54 | 78.59 | 93.19 | 2.67 |
| course-llm:latest | Study | 0.06 | 29.03 | 120.45 | 2.57 |
| qwen3:8b | Clean | 0.07 | 4.92 | 19.64 | 2.65 |
| qwen3:8b | Study | 0.05 | 4.64 | 88.88 | 2.56 |
| llama3:latest | Clean | 18.49 | 52.17 | 66.36 | 2.75 |
| llama3:latest | Study | 0.05 | 29.94 | 107.53 | 2.89 |

Llama 3 corrected punctuation, removed filler and retained the date, two failed tests, owner, budget and absence of launch approval. Both 8B tags repeated the uncorrected input. All three sets of notes covered major topics but introduced assumptions about motives or next steps. Check notes against raw text. Qwen3 4B failed both tasks and a standalone retry stalled. No successful throughput figure is available for that tag. Llama 3 is a tentative local fallback, not a guarantee of accuracy. Qwen3 1.7B was not installed or benchmarked.

### Final release recheck

The installed NSIS build is 120,282,699 bytes (114.71 MiB). All 53 Python tests passed with local inference enabled, including Tiny and Llama 3. Four export tests passed. Startup, backend ownership, duplicate launch handling and the installed model inventory were checked after the in-place update. The manager listed Tiny, Base, Small and four completion tags, excluding the embedding model.

The final four-thread Llama 3 run used the same synthetic fixture. Peak memory includes Python, Ollama and llama-server working sets sampled together. It is not a measurement of total system memory. CPU includes those processes, with 100% equal to one logical core.

| Operation | Model load s | First text s | Total s | Tokens/s | Peak MiB | Peak CPU % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Clean | 26.026 | 60.125 | 71.469 | 3.44 | 5274 | 431.3 |
| Study | 0.037 | 31.109 | 99.015 | 3.17 | 5133 | 453.9 |

The refinement preserved the six main details. Study retained those details but added recommendations about prioritization and assigned extra work to the speaker's colleague. Verify commitments before sharing notes. The long CPU latency favors using this model as an offline option rather than relying on instant results.

## Remaining verification and work

1. On a clean Windows profile, check setup, upgrade, uninstall, shortcuts, tray quit, microphone, system audio, clipboard, keyboard navigation and installation without a key. Confirm daily operation with the network disabled and all operations set local. The current release has no signed installer.
2. Exercise large Whisper downloads and cancellation, low disk space, corruption, Ollama restarts and removal with a disposable model. Model management is explicit. Only Whisper files with upstream digests have digest verification. Test proxy and custom storage setups. Add clickable runtime installer navigation and per-drive free space to the manager.
3. Test cloud streaming with real credentials, quotas and provider changes. Current fallback is immediate with timed cooldowns, not repeated retries. Validate exact per-model token budgets, long lecture reduction, and source reference reconciliation across mixed providers. Check word-level timing in a dedicated UI. No live recognition during capture.
4. Persist interrupted work across crashes. Current previews and most cancellation drafts are session-only. Failed WAV retry keeps the latest file path in memory, with temporary audio on disk until successful retry. Verify cleanup and add a restart recovery browser. Implement a version-history picker for the stored revisions. Test long-job navigation and quitting during note generation or downloads. Blocking provider calls can delay cancellation until a yield or timeout.
5. Benchmark more voices, longer and bilingual material and repeat cold runs in isolation. Validate Ollama memory accounting with a process monitor. Recheck Qwen3 4B stability. Add quality scoring by independent human reviewers. Avoid cloud uploads without permission.
6. Harden local IPC against other same-user programs. The previous backend had no shared secret. The additional desktop-header check is browser isolation, not a per-session credential. Keep the service on loopback.

## Future live ASR

Evaluate a separate [Sherpa streaming Zipformer transducer](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/online-transducer/index.html) and lightweight streaming recognizers on the same microphone buffers. The existing GigaSpeech keyword model only detects phrases. Keep it separate. Compare against [Whisper sliding-window recognition and local agreement](https://github.com/ufal/whisper_streaming). Use VAD to limit silence, show tentative words separately, stabilize overlapping hypotheses by timestamp and prefix agreement, and reconcile a higher-accuracy second pass after Stop. Measure time to stable words, revisions, endpoint latency, WER, CPU and battery impact before enabling this experimentally.
