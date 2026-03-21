---
marp: true
theme: default
paginate: true
size: 16:9
style: |
  section {
    font-family: "Aptos", "Segoe UI", sans-serif;
    background: linear-gradient(135deg, #f7f4ea 0%, #eef4ff 45%, #f5fbf7 100%);
    color: #1a2533;
    padding: 48px;
  }
  h1, h2, h3 {
    color: #0f3d57;
  }
  code {
    background: rgba(15, 61, 87, 0.08);
  }
  pre {
    border: 1px solid rgba(15, 61, 87, 0.14);
    border-radius: 14px;
    font-size: 0.72em;
  }
  strong {
    color: #8a3b12;
  }
  blockquote {
    border-left: 6px solid #2d6a8c;
    padding-left: 16px;
  }
  .figure-row {
    display: flex;
    gap: 24px;
    margin-top: 16px;
  }
  .figure-card {
    flex: 1;
    background: rgba(255, 255, 255, 0.72);
    border: 1px solid rgba(15, 61, 87, 0.14);
    border-radius: 18px;
    padding: 18px;
    box-sizing: border-box;
  }
  .figure-card h3 {
    margin: 0 0 8px;
    font-size: 0.95em;
  }
  .figure-card img {
    width: 100%;
    height: 360px;
    object-fit: contain;
    display: block;
    background: #fff;
    border-radius: 12px;
  }
  .mini {
    font-size: 0.72em;
    color: #355166;
  }
  .image-text {
    display: flex;
    gap: 24px;
    margin-top: 12px;
    align-items: stretch;
  }
  .image-pane {
    flex: 1.15;
    background: rgba(255, 255, 255, 0.72);
    border: 1px solid rgba(15, 61, 87, 0.14);
    border-radius: 18px;
    padding: 18px;
    box-sizing: border-box;
  }
  .image-pane img {
    width: 100%;
    height: 360px;
    object-fit: contain;
    display: block;
    background: #fff;
    border-radius: 12px;
  }
  .text-pane {
    flex: 0.85;
    background: rgba(255, 255, 255, 0.72);
    border: 1px solid rgba(15, 61, 87, 0.14);
    border-radius: 18px;
    padding: 22px 24px;
    box-sizing: border-box;
  }
  .text-pane h3 {
    margin: 0 0 12px;
    font-size: 0.98em;
  }
  .text-pane li {
    font-size: 0.82em;
    line-height: 1.5;
  }
---

# OpenAI Batch API 入門

研究・業務でまとめて推論したいときの実践ガイド

- 目的: 「ループ処理」と「バッチ処理」の違いを理解する
- ゴール: 実際に `.jsonl` を作って Batch を投げられるようになる
- 実演: Python で `prepare -> submit -> show -> download`

---

## 今日の流れ

1. バッチ処理とは
   1. 大量のリクエストを処理させたい
   2. バッチ処理とループ処理の比較
2. 実行の流れ
   1. 入力ファイル `.jsonl` の作り方
   2. API 実行デモ

---

## 研究における大量処理

- 例: 常識推論の評価用に 1000 問の QA データを用意した
- やりたいこと: 同じ形式の質問を LLM にまとめて解かせたい

<div class="image-text">
  <div class="image-pane">
    <img src="./figs/openai-batch-lecture/loop.png" alt="ループ処理の図" />
  </div>
  <div class="text-pane">
    <h3>欠点</h3>
    <ul>
      <li>レート制限（ユーザーがAPIを使いすぎないようにするための制限）に引っかかる</li>
      <li>処理の間，プログラムを動かし続けなくてはいけない</li>
    </ul>
  </div>
</div>

---

## バッチ処理

<div class="image-text">
  <div class="image-pane">
    <img src="./figs/openai-batch-lecture/batch.png" alt="バッチ処理の図" />
  </div>
  <div class="text-pane">
    <h3>欠点の解消</h3>
    <ul>
      <li>レート制限に（基本的に）引っかからない</li>
      <li>まとめて実行できる</li>
    </ul>
  </div>
</div>

---

## メリット・デメリット

|            | メリット               | デメリット                                                   |
| ---------- | ---------------------- | ------------------------------------------------------------ |
| ループ処理 | 結果がすぐに帰って来る | レート制限に引っかかる<br>プログラムを実行し続ける必要がある |
| バッチ処理 | 料金が安い（通常の半分）<br>レート制限に引っかからない<br>非同期に実行できる | 実行と結果の回収にラグがある |

## 研究において

基本的にデータセットの処理をさせるときはバッチ処理を使おう

---

## 全体の流れ

1. リクエストを 1 行 1 JSON の `.jsonl` にする
2. 入力ファイルを `purpose=batch` としてアップロード
3. `batches.create()` で batch job を作る
4. `batches.retrieve()` で状態確認
5. `output_file_id` を使って結果をダウンロード

ポイント:

- 入力は JSONL
- 結果の行順は入力順とは限らない
- そのため **`custom_id` を必ず付ける**

---

## 入力ファイルの形

1 行ごとに 1 リクエストを書きます。

```json
{
  "custom_id":"commonsense-001",
  "method":"POST","url":"/v1/responses",
  "body":{
    "model":"gpt-4.1-mini",
    "instructions":"あなたは丁寧な日本語アシスタントです。",
    "input":"雨が降った後の地面は濡れていると思いますか？はいかいいえで答えてください．",
    "max_output_tokens":250
  }
}
...
```

注意:

- `method`，`url` は固定
- `body` は、通常リクエストと同じ形


---

## 実演コード 1: JSONL を作る

```python
for index, item in enumerate(prompts, start=1):
    request_line = {
        "custom_id": item.get("id") or f"request-{index}",
        "method": "POST",
        "url": "/v1/responses",
        "body": {
            "model": model,
            "instructions": system_prompt,
            "input": f"タイトル: {item['title']}\n依頼: {item['prompt']}",
            "max_output_tokens": max_output_tokens,
        },
    }
    lines.append(json.dumps(request_line, ensure_ascii=False))
```

ポイント:

- `input` に LLM へ渡したい問題文を入れる
- オプションは JSON 形式で渡す

---

## 実演コード 2: ファイルをアップロードして Batch 作成

```python
with open(batch_input_path, "rb") as batch_file:
    uploaded_file = client.files.create(
        file=batch_file,
        purpose="batch",
    )

batch = client.batches.create(
    input_file_id=uploaded_file.id,
    endpoint="/v1/responses",
    completion_window="24h",
)
batch_id = batch.id
```

ポイント:

- 入力ファイルを OpenAI にアップロードしてから batch を起動する
- `batch_id` は後で結果確認に使うので保存しておく

---

## 実演コード 3: 状態確認

```python
batch = client.batches.retrieve(batch_id)

print(batch.status)
print(batch.request_counts)
print(batch.output_file_id)
print(batch.error_file_id)
```

ポイント:

- `status` で現在の状態（実行中，完了，失敗）を見る
- `request_counts` で完了件数や失敗件数を見る
- `output_file_id` と `error_file_id` で結果ファイルを取得する

---

## 実演コード 4: 結果をダウンロード

```python
response = client.files.content(batch.output_file_id)
text = response.text
print(text)
```

重要:

- 成功結果は `output_file_id`
- 失敗結果は `error_file_id`
- 結果順は保証されないので `custom_id` で突き合わせる

---

## まとめ

- Batch API は大量処理向け
- 流れは `JSONL -> upload -> submit -> retrieve -> download`
- `custom_id` が実務上かなり重要
- 新規実装なら `/v1/responses` ベースで考えると説明しやすい

おまけ：

- 今回の資料，及びコードはコーディングAI (Codex) が作ったものを手直ししたものです
- みんなもコーディングAIを使おう！！

---

## 公式ドキュメント

- Batch API guide  
  https://platform.openai.com/docs/guides/batch
- Batch API reference  
  https://platform.openai.com/docs/api-reference/batch/retrieve
- Responses API guide  
  https://platform.openai.com/docs/guides/text?api-mode=responses
- Responses API migration guide  
  https://platform.openai.com/docs/guides/responses-vs-chat-completions
