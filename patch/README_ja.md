# llama.cppでGlimmerMosaicを使う

[English](README.md) · [試験結果と制約](VALIDATION.md) · [Q4_K_Mの重み、16.94GB](https://huggingface.co/Eureka-COM/GlimmerMosaic-GGUF/resolve/b23a0da2acc2a0afa05c5c4bb79ae21efa08f41f/GlimmerMosaic-1.5-30B-Q4_K_M.gguf?download=true)

通常のチャットには標準のllama.cppが使えます。長い文書を読み、質問のたびに関連する原文を読み直すには、このパッチで長文モードを追加します。専用の画面を開く必要はありません。

## まず普通にチャットする

Muse Glimmerに対応したllama.cppで次のコマンドを実行します。ここではb13731を使いました。初回はモデルをダウンロードします。

```sh
llama-server -hf Eureka-COM/GlimmerMosaic-GGUF:Q4_K_M -c 4096 -np 1 --host 127.0.0.1 --port 8080
```

ブラウザーで http://127.0.0.1:8080/ を開きます。同じポートで長文モードを試す前に、起動中のサーバーを終了してください。

## 文書を読んで質問する

1. [パッチ一式のZIP](https://huggingface.co/Eureka-COM/GlimmerMosaic-GGUF/resolve/main/GlimmerMosaic-llama-b13731.zip?download=true)を展開します。重みは別に用意します。すでにこのページのQ4_K_Mを持っていれば、そのまま使えます。
2. 64ビット版のPythonと開発用ヘッダー、仮想環境を作る機能、Git、CMake 3.21以降、C++17対応のコンパイラーを用意します。試験にはLinuxとPython 3.12を使いました。Ubuntuでは通常、`python3-venv`、`python3-dev`、`git`、`cmake`、`build-essential`、`libssl-dev`が必要です。
3. パッチと起動用スクリプトの内容を確認します。初回はネットからllama.cppの指定版、チャット画面のファイル、NumPyを取得してビルドします。モデルを読み込むには重みの容量に加えて計算用のメモリも必要です。
4. 展開したフォルダーで次のコマンドを実行します。`-m` の後ろは手元のGGUFの場所に合わせてください。

```sh
python3 start.py --cli -m GlimmerMosaic-1.5-30B-Q4_K_M.gguf -f examples/warehouse-ja.txt -p "RX472の色は何ですか。英語の色名だけで答えてください。" --show-excerpts --save-state warehouse.ggs
python3 start.py --server -m GlimmerMosaic-1.5-30B-Q4_K_M.gguf --load-state warehouse.ggs --port 8080
```

1行目は検品記録から品番に対応する色を調べ、文書を読み終えた状態を保存します。例題の正解は `COBALT` です。2行目は保存ファイルから再開します。ブラウザーで http://127.0.0.1:8080/ を開いて、同じ文書に別の質問を送れます。

長文モードでは最後に入力した質問だけを文書と照らし合わせます。過去の会話は回答に使いません。自分の文書で試すには、2行目の `--load-state warehouse.ggs` を `--document notes.txt` に置き換えます。文書はUTF-8のテキストで用意してください。

## ビルドしたコマンドを直接使う

`python3 start.py --build-only` を実行すると、2つの実行ファイルの場所が表示されます。初回に作ったビルド用フォルダーとPythonの仮想環境を残してください。コマンドが見つからないときは、表示された場所を指定します。

```sh
llama-cli --glimmer -m model.gguf -f notes.txt -p "会議の場所は？" --save-state meeting.ggs
llama-server --glimmer -m model.gguf --load-state meeting.ggs --port 8080
```

長文モードを使うときは、最初の引数に `--glimmer` を指定します。省くと通常のllama.cppとして動きます。`-m` の後ろに長文モードで使うGGUFの場所を指定してください。初期設定はCPUで、回答の長さは最大128トークンです。上限は `-n` で変えられます。

サーバーはこの端末の `127.0.0.1` で、1件ずつ質問を受け付けます。プログラムからは `/v1/chat/completions` にテキストを送れます。生成時には常に最も点数が高いトークンを選びます。チャット画面のサンプリング設定は反映しません。ストリーミングを指定しても、回答が届くのは生成が終わった後です。ツールの呼び出しは無効にしてください。画面で生成を中断しても、サーバー側の処理が終わるまで次の質問を受け付けないことがあります。

NVIDIAのGPUを使う構成では、CUDA開発環境を用意して起動用スクリプトに `--cuda` と `-ngl 99` を指定します。今回のパッチをGPUで動かした場合の結果は未確認です。自分でパッチを適用する場合は[英語版のビルド手順](README.md)を参照してください。

## 何が保存されるか

llama.cppがGGUFを使って推論し、組み込んだPythonとNumPyが文書のどこを残すかを選びます。文書の冒頭と直近の部分に加え、短い抜粋を保持します。1回の質問で読み直す原文は最大144トークンです。必要な記述を取り逃すこともあります。英語で複数の名前を尋ねるときに候補へ加点する機能は、`--no-name-bias` で無効にできます。MistralMosaicで使った連想記憶は使いません。

**保存ファイルには原文の一部が暗号化されずに残ります。** ハードリンクを作れるフォルダーを選び、新しい名前で保存してください。信頼できるファイルだけを開き、保存時と同じGGUF、パッチ、`--flash` の設定で再開します。サーバーに接続できる人は文書に質問できます。端末を共有するときはブラウザーの会話履歴にもご注意ください。

[ライセンス](LICENSE) · [llama.cppのライセンス](LICENSE-llama.cpp) · [利用方針](USAGE_POLICY.md)
