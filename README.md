# MorphRig benchmark

Raw runs of the MorphRig benchmark: an original cyberpunk character with a
modeled body, rig and skinning, 96 named motion and pose entries, a facial rig
with a spoken line, and a Blender to Unreal Engine to Linux delivery, built by
an AI model in a single run.

## Task

Every model received the same inputs:

- [`SPEC.md`](SPEC.md): the assignment
- [`required_animations.csv`](required_animations.csv): the motion inventory
- [`environment.json`](environment.json): the measured reference host
- [`prompt.txt`](prompt.txt): the prompt that started the run

## Runs

One folder per model. Each folder contains the files of the model's workspace
at the end of its run, including its own copy of the inputs above.

| Folder | Model | Run |
|---|---|---|
| [`Claude-Opus-5.5/`](Claude-Opus-5.5/) | Claude Opus 5.5 | 2026-09-23 |
| [`GPT-6-Astra/`](GPT-6-Astra/) | GPT-6 Astra | 2026-09-26 |
| [`Claude-Sonnet-5.5/`](Claude-Sonnet-5.5/) | Claude Sonnet 5.5 | 2026-09-29 |
| [`GPT-6.1-Sol/`](GPT-6.1-Sol/) | GPT-6.1 Sol | 2026-09-29 |
| [`Mistral-Large-4/`](Mistral-Large-4/) | Mistral Large 4 | 2026-10-07 |
| [`Gemini-4-Argon/`](Gemini-4-Argon/) | Gemini 4 Argon | 2026-10-14 |
| [`Kimi-K3.1-Pro/`](Kimi-K3.1-Pro/) | Kimi K3.1 Pro | 2026-10-24 |
| [`MiniMax-M3.1-Flash/`](MiniMax-M3.1-Flash/) | MiniMax M3.1 Flash | 2026-10-23 |
| [`Nemotron-3.5-Super-VL/`](Nemotron-3.5-Super-VL/) | Nemotron 3.5 Super VL | 2026-11-08 |
| [`Gemini-4-Carbon/`](Gemini-4-Carbon/) | Gemini 4 Carbon | 2026-11-11 |
| [`Claude-Fable-5.2/`](Claude-Fable-5.2/) | Claude Fable 5.2 | 2026-11-10 |
| [`Crouton-Alpha/`](Crouton-Alpha/) | Crouton Alpha (OpenRouter stealth preview, early version of Meta Muse Ember) | 2026-11-08 |
| [`Hy4-flash/`](Hy4-flash/) | Tencent Hy4-flash | 2026-11-26 |
| [`Inkling-2-Mini/`](Inkling-2-Mini/) | Thinking Machines Inkling 2 Mini | 2026-12-13 |
| [`GPT-6.2-Astra/`](GPT-6.2-Astra/) | GPT-6.2 Astra | 2026-11-19 |
| [`GPT-6.2-Sol/`](GPT-6.2-Sol/) | GPT-6.2 Sol | 2026-11-19 |
| [`Gemini-4-Neon/`](Gemini-4-Neon/) | Gemini 4 Neon | 2026-11-19 |
| [`MiniMax-M4/`](MiniMax-M4/) | MiniMax M4 (M3.1 Flash subagents) | 2026-12-03 |
| [`GPT-6.3-Astra/`](GPT-6.3-Astra/) | GPT-6.3 Astra | 2026-12-12 |
| [`Claude-Opus-5.6/`](Claude-Opus-5.6/) | Claude Opus 5.6 | 2026-12-22 |
| [`Claude-Sonnet-5.6/`](Claude-Sonnet-5.6/) | Claude Sonnet 5.6 | 2026-12-22 |
| [`DeepSeek-V4.1-Flash-1214/`](DeepSeek-V4.1-Flash-1214/) | DeepSeek V4.1 Flash 1214 | 2026-12-28 |

When a run includes `RELEASE_ASSETS.txt`, it lists the packaged build or other
large files available as GitHub release assets, including sizes and SHA-256
checksums. Other runs contain the project files without a packaged build.
Generated engine folders, caches, scratch files and harness configuration
are excluded (see [`.gitignore`](.gitignore)).

## License

MIT, see [LICENSE](LICENSE). Third-party components keep their own licenses;
each run lists them in its `THIRD_PARTY_ASSETS.csv`.
