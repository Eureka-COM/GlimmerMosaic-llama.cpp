# GlimmerMosaic for llama.cpp

Use the original `llama-cli` and `llama-server` commands for ordinary generation. This patch adds a document mode to both programs. Put `--glimmer` first to read a UTF-8 text file, reread relevant passages for each question and optionally save the document state. The new mode uses the embedded Python interpreter and NumPy for passage selection. llama.cpp handles inference with the GGUF weights. There is no separate desktop interface to start.

[日本語](README_ja.md) · [Test results](VALIDATION.md) · [Q4_K_M, 16.94 GB](https://huggingface.co/Eureka-COM/GlimmerMosaic-GGUF/resolve/b23a0da2acc2a0afa05c5c4bb79ae21efa08f41f/GlimmerMosaic-1.5-30B-Q4_K_M.gguf?download=true)

## Standard chat

With a build of llama.cpp that supports Muse Glimmer, this starts the usual chat server. Version b13731 is the reference for this release. The command downloads the model if necessary.

```sh
llama-server -hf Eureka-COM/GlimmerMosaic-GGUF:Q4_K_M -c 4096 -np 1 --host 127.0.0.1 --port 8080
```

Open http://127.0.0.1:8080/ in your browser. Stop the server before starting a second server on the same port.

## Read a document

Download the [patch kit](https://huggingface.co/Eureka-COM/GlimmerMosaic-GGUF/resolve/main/GlimmerMosaic-llama-b13731.zip?download=true) and unzip it. The kit includes a small example document. Supply the model separately. Reuse the Q4_K_M file linked above if you already have it. The launcher never downloads the model.

Use a 64-bit Python installation with virtual environments and matching development headers, Git, CMake 3.21 or newer and a C++17 compiler. Python 3.12 was used for testing. On Debian or Ubuntu these are typically provided by `python3-venv`, `python3-dev`, `git`, `cmake`, `build-essential` and `libssl-dev`. The first build needs internet access for the pinned llama.cpp source, its chat assets and NumPy. Review the patch and launcher before running them.

Run these commands from the extracted folder. Change the model path to point at your file. Leave enough memory for the model and its working buffers in addition to the saved state.

```sh
python3 start.py --cli -m GlimmerMosaic-1.5-30B-Q4_K_M.gguf -f examples/warehouse-ja.txt -p "RX472の色は何ですか。英語の色名だけで答えてください。" --show-excerpts --save-state warehouse.ggs
python3 start.py --server -m GlimmerMosaic-1.5-30B-Q4_K_M.gguf --load-state warehouse.ggs --port 8080
```

The first command asks for the color of item RX472 and saves the document. The two records in the example point to **COBALT**. The second command restores it. Open http://127.0.0.1:8080/ and ask another question. The server reads only the last user question for each answer. It does not incorporate earlier chat turns, system messages or tools. Include the full question each time. For a new file, start the server with `--document notes.txt` in place of `--load-state warehouse.ggs`.

## Use the built programs directly

`python3 start.py --build-only` prints the paths to both programs. The launcher builds under your user cache on first use. Keep the Python environment and the build directory together. Use the printed paths if the executables are not on your PATH. The first argument selects the document mode.

```sh
llama-cli --glimmer -m model.gguf -f notes.txt -p "Where is the meeting?" --save-state meeting.ggs
llama-server --glimmer -m model.gguf --load-state meeting.ggs --port 8080
```

Omit `--glimmer` for ordinary llama.cpp behavior. The document mode requires a local file via `-m`. Its defaults are CPU inference, greedy decoding, a maximum of 128 generated tokens per answer and a single document. Use `-n` to change the answer limit. The server binds to 127.0.0.1 and accepts text requests at `/v1/chat/completions`. It can serve one model request at a time. The streaming response is sent in a single batch after generation. Sampling controls in the chat interface have no effect in document mode. Leave tools off. If you stop a response in the browser, the server may finish computing it before it can accept another request.

For NVIDIA builds, add `--cuda` to the launcher and `-ngl 99` to the inference arguments. This requires the CUDA toolkit and a compatible compiler. CPU and CUDA have separate build directories. The patch itself has only been tested on Linux CPU.

## Apply the patch yourself

Start from a clean checkout of [llama.cpp b13731](https://github.com/ggml-org/llama.cpp/tree/3c13a6e30951f860e91391cc898ed1407daa3c73). Keep this folder outside the checkout. From the checkout, set `KIT` to the extracted folder and run the following commands.

```sh
KIT=/path/to/extracted-kit
test "$(git rev-parse HEAD)" = "$(cat "$KIT/BASE")" &&
git apply --check "$KIT/glimmer-mosaic.patch" &&
git apply "$KIT/glimmer-mosaic.patch" &&
python3 -m venv .venv &&
. .venv/bin/activate &&
python -m pip install -r tools/glimmer/requirements.txt &&
HF_UI_VERSION=b13731 cmake -S . -B build -DLLAMA_GLIMMER=ON -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DPython3_EXECUTABLE="$VIRTUAL_ENV/bin/python" -DCMAKE_BUILD_TYPE=Release &&
cmake --build build --target llama-cli llama-server --parallel 2
```

## Limits and privacy

The document mode keeps recent tokens, a prefix and short passages selected from the source. It may miss important lines. It can reread up to 144 tokens per answer. A score adjustment helps with some requests for English lists of names. Use `--no-name-bias` to disable it. The model is unchanged. This mode uses passage retrieval and does not run the MistralMosaic associative memory architecture.

Saved `.ggs` files contain unencrypted parts of the original document. Use a trusted local directory that supports hard links. Saving requires a new path. Restore with the same GGUF file, patch and flash setting. Anyone with access to the local server can ask about the document. Keep the server on a trusted computer and review the browser's chat history before sharing the computer.

[License](LICENSE) · [llama.cpp license](LICENSE-llama.cpp) · [Usage policy](USAGE_POLICY.md)
