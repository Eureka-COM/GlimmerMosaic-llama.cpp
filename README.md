# GlimmerMosaic for llama.cpp

[GGUF weights on Hugging Face](https://huggingface.co/Eureka-COM/GlimmerMosaic-GGUF) · [Patch kit and checksum](https://github.com/Eureka-COM/GlimmerMosaic-llama.cpp/releases/tag/b13731) · [Setup](patch/README.md) · [日本語の手順](patch/README_ja.md) · [Test results](patch/VALIDATION.md)

Use standard llama.cpp for everyday chat with Muse Glimmer 1.5-30B. This optional patch for [llama.cpp b13731](https://github.com/ggml-org/llama.cpp/tree/3c13a6e30951f860e91391cc898ed1407daa3c73) adds a document mode to `llama-cli` and `llama-server`. You can save a document, reopen it and ask questions. For each question, the reader selects passages to reread. It can miss relevant text. Each question stands on its own.

## Try it with your own text

Download a [GlimmerMosaic GGUF file](https://huggingface.co/Eureka-COM/GlimmerMosaic-GGUF/tree/main) or reuse one you already have. The patch kit contains no model weights. Check the [build prerequisites](patch/README.md#read-a-document) first. The launcher needs Python with development headers, Git, CMake and a C++17 compiler. The first build downloads the pinned source, chat interface and NumPy.

From a Git clone, enter the `patch` directory. If you downloaded the release ZIP, open the extracted folder instead. Replace both paths below with your local GGUF and a UTF-8 text file.

```sh
python3 start.py --server -m /path/to/model.gguf --document /path/to/notes.txt --port 8080
```

Open [the local chat](http://127.0.0.1:8080/) and ask about the document. The [step-by-step example](patch/README.md#read-a-document) shows how to save and reopen it. **Saved files contain unencrypted excerpts from your document.**

## Files and tests

The [patch directory](patch/) mirrors the [Hugging Face kit](https://huggingface.co/Eureka-COM/GlimmerMosaic-GGUF/tree/main/patch). See the [model overview](https://huggingface.co/Eureka-COM/GlimmerMosaic) for the separate BF16 runtime.

We tested the patched commands on a Linux ARM64 CPU with a small synthetic model. The [earlier Q4 results](patch/VALIDATION.md) used the same passage selection code in a separate runner. We have not verified the patched commands with the full 30B model, CUDA or Windows.

[License](patch/LICENSE) · [llama.cpp license](patch/LICENSE-llama.cpp) · [Muse Glimmer usage policy](patch/USAGE_POLICY.md)
