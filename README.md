# OpenAI Batch API レクチャー資料

このディレクトリには、後輩向けの OpenAI Batch API 説明用スライドと、実演に使える Python サンプルコードを入れています。

## 収録内容

- `slides/openai-batch-lecture.md`: Marp でそのまま使える講義スライド
- `src/batch_demo.py`: Batch API の準備、投入、状態確認、結果取得を行うデモコード
- `data/prompts.json`: デモ用の入力データ

## セットアップ

```powershell
Copy-Item .env.example .env
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

`.env` に `OPENAI_API_KEY` を設定してください。

## デモ実行

```powershell
python src/batch_demo.py prepare
python src/batch_demo.py submit
python src/batch_demo.py show
python src/batch_demo.py download
```

`show` と `download` は、直前に作成した `batch_id` を `output/latest-batch.json` から自動で読みます。必要なら `python src/batch_demo.py show batch_xxx` のように明示指定もできます。

## スライドの出力

Marp CLI を使う場合の一例です。

```powershell
npx.cmd @marp-team/marp-cli slides/openai-batch-lecture.md --pdf
```

## 参考

- Batch API guide: https://platform.openai.com/docs/guides/batch
- Batch API reference: https://platform.openai.com/docs/api-reference/batch/retrieve
- Responses API guide: https://platform.openai.com/docs/guides/text?api-mode=responses
- Responses vs Chat Completions: https://platform.openai.com/docs/guides/responses-vs-chat-completions
