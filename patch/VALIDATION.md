# GlimmerMosaic document mode for llama.cpp — validation

[Setup](README.md) · [日本語の手順](README_ja.md) · [Question-level results](results/frequency.csv) · [Snapshot checks](results/snapshots.csv) · [Retrieval checks](results/diagnostics.csv)

There are two sets of measurements. The integration tests exercise the patched commands with a small synthetic model. The earlier inference tests use the public Q4_K_M weights and the same underlying reader. No score below measures an improvement over the original BF16 model.

## Patched commands

The base is [llama.cpp b13731](https://github.com/ggml-org/llama.cpp/tree/3c13a6e30951f860e91391cc898ed1407daa3c73). We built on Linux ARM64 with GCC 13.3, Python 3.12, NumPy 2.6 and CPU inference. We used the standard llama.cpp HTTP server and its b13731 chat assets. No model was trained for this release.

- Without `--glimmer`, a fixed-seed short generation with the synthetic model produced byte-identical standard output from the original and patched CLI.
- With `--glimmer`, the production loader rejected the synthetic model as expected. For the remaining synthetic checks, a separate test build used its own model allowlist and shape. The distributed patch accepts only the published GlimmerMosaic files.
- The test build read 8,133 tokens and reread both rows linking A123 to B234 and B234 to C345. Restoring in another process reproduced the answer tokens, first score vector digest, excerpt digest and retained byte count. A changed question produced different scores. Corrupting one byte of the snapshot caused rejection.
- A server restored the CLI snapshot. A second, different question followed by the first question again produced the original answer and first score digest. Both regular JSON and event-stream responses were checked. The server rejected invalid inputs and requests from an unrelated web origin, then answered a valid request.
- Seven native integration tests and five passage-selection tests passed. The production CLI also checked the token streams of all 102 public examples. That count describes input verification, not 102 new answers.

The synthetic model has random weights. These tests check software behavior, not language quality. The patched CLI and server have not been benchmarked with the 30B model. Windows, GPU execution with this patch and million-token quality are unverified.

## Earlier Q4_K_M measurements

The following tests used the reader before it was packaged as a llama.cpp patch. The selection, document state and native inference code came from the same tested files. The CLI and HTTP integration are new. We used [this Q4_K_M release](https://huggingface.co/Eureka-COM/GlimmerMosaic-GGUF/blob/b23a0da2acc2a0afa05c5c4bb79ae21efa08f41f/SHA256SUMS) without converting it back to BF16. Both modes used the same GGUF on the same device per question. Each answer was greedy, with a limit of 50 tokens in the frequency test.

| Measure | Document mode | Standard global attention |
| --- | ---: | ---: |
| Exact three-word lists, four paired inputs | 4/4 | 4/4 |
| Exact lists, three previously difficult inputs | 0/3 | 3/3 |
| All seven inputs | 4/7 | 7/7 |
| Retained state after reading | 150.4 MB | 462.1–519.2 MB |
| Median time to read and answer once | 75.2 s | 32.2 s |

The documents had 28,542 to 32,829 tokens. The task required all three most frequent words exactly once, in any order. Each miss repeated a word. The [per-question CSV](results/frequency.csv) shows expected and generated answers. The three difficult inputs had previously given device-dependent results. This selection cannot estimate general accuracy.

The retained state includes the serialized native sequence and the document reader's passage and score arrays. It excludes the model, active context, temporary buffers and other runtime allocations. MB uses decimal units. The times exclude model loading. We measured on Linux x86-64, with the official b13731 CUDA 12.8 plugin, 99 layers requested for GPU offload, FP16 KV storage and flash attention disabled. They do not predict CPU performance. The host reported A100 80GB PCIe devices with inconsistent hardware details, so its physical GPU configuration is unconfirmed.

For cases 12000 and 13000, every score across all 4,096 initial positions and all 202,048 vocabulary entries matched the same Q4_K_M under standard attention. A new process on the same device reproduced the saved sequence and answer. On two linked-record probes the reader recovered COBALT and AMBER. With rereading disabled under the same recent-context restriction, it answered Blue twice. These results apply only to those probes.

## Recheck the inputs and answers

After building the patch, substitute the path to your executable and model file. The examples in this kit come from [the pinned evaluation inputs](https://huggingface.co/datasets/Eureka-COM/GlimmerMosaic-Eval/tree/d34b63cf4dc4a16ebbdfacc0138996ea9fac7038/comparison).

```sh
llama-cli --glimmer --inspect --examples examples --case 12000 --case 13000
llama-cli --glimmer -m model.gguf --examples examples --case 12000 --mode focused --mode standard --json
```

The examples read token IDs directly. The expected answers in the results directory are for scoring only. Other case IDs are 13000, 12001, 13001, 4959, 4999 and 5001. Add `--save-state example.ggs` for one case to create a new snapshot. Restored documents only support bounded modes. A different backend can produce different scores.
