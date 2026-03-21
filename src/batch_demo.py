from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "output"
PROMPTS_PATH = DATA_DIR / "prompts.json"
BATCH_INPUT_PATH = DATA_DIR / "batch-requests.jsonl"
LATEST_BATCH_PATH = OUTPUT_DIR / "latest-batch.json"

MODEL = os.getenv("OPENAI_BATCH_MODEL", "gpt-4.1-mini")
MAX_OUTPUT_TOKENS = int(os.getenv("OPENAI_BATCH_MAX_OUTPUT_TOKENS", "250"))
SYSTEM_PROMPT = (
    "あなたは研究室メンバー向けの丁寧な日本語アシスタントです。"
    "結論を先に述べ、必要なら箇条書きで簡潔に説明してください。"
)


def build_client() -> OpenAI:
    """API キーを読み込み、OpenAI クライアントを作る。"""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(".env に OPENAI_API_KEY を設定してください。")
    return OpenAI(api_key=api_key)


def load_prompts() -> list[dict[str, Any]]:
    """講義用の入力データを読み込む。"""
    prompts = json.loads(PROMPTS_PATH.read_text(encoding="utf-8"))
    if not isinstance(prompts, list) or not prompts:
        raise RuntimeError("data/prompts.json は空ではない配列である必要があります。")
    return prompts


def prepare_batch_input() -> None:
    """
    prepare:
    prompts.json を読み込み、Batch API に渡す JSONL を作る。
    この段階ではまだ API は呼ばず、入力ファイルの準備だけを行う。
    """
    prompts = load_prompts()
    lines: list[str] = []

    for index, item in enumerate(prompts, start=1):
        custom_id = item.get("id") or f"request-{index}"
        premise = item.get("premise") or ""
        hypothesis = item.get("hypothesis") or ""
        if not premise or not hypothesis:
            raise RuntimeError(f"prompts.json の {custom_id} に premise または hypothesis がありません。")

        # 1 行が 1 リクエストになるように、Responses API 形式の JSON を組み立てる。
        request_line = {
            "custom_id": custom_id,
            "method": "POST",
            "url": "/v1/responses",
            "body": {
                "model": MODEL,
                "instructions": SYSTEM_PROMPT,
                "input": f"状況: {premise}\n仮説: {hypothesis}\n与えられた状況から仮説が常に成り立つか考えてください．選択肢は以下の3つです．\n1. 常に成り立つ\n2. 成り立つ場合も成り立たない場合もある\n3. 常に成り立たない\n",
                "max_output_tokens": MAX_OUTPUT_TOKENS,
            },
        }
        lines.append(json.dumps(request_line, ensure_ascii=False))

    BATCH_INPUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"JSONL を作成しました: {BATCH_INPUT_PATH}")
    print(f"リクエスト数: {len(lines)}")
    print(f"モデル: {MODEL}")


def submit_batch() -> None:
    """
    submit:
    prepare で作った JSONL を Files API にアップロードし、
    そのファイルを入力として Batch Job を作成する。
    """
    client = build_client()
    if not BATCH_INPUT_PATH.exists():
        print("先に batch 入力ファイルを作成します。")
        prepare_batch_input()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Batch API は JSONL を直接受け取らないため、最初に Files API へ送る。
    with BATCH_INPUT_PATH.open("rb") as batch_file:
        uploaded_file = client.files.create(file=batch_file, purpose="batch")

    # アップロード済みファイル ID を使って、非同期の Batch Job を作成する。
    batch = client.batches.create(
        input_file_id=uploaded_file.id,
        endpoint="/v1/responses",
        completion_window="24h",
        metadata={
            "lecture": "openai-batch-api",
            "created_by": "codex-demo",
        },
    )

    # 後続の show / download で再利用できるように、最新の batch_id を保存する。
    LATEST_BATCH_PATH.write_text(
        json.dumps(
            {
                "batch_id": batch.id,
                "input_file_id": uploaded_file.id,
                "created_at": batch.created_at,
                "endpoint": batch.endpoint,
                "status": batch.status,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"アップロード済みファイル: {uploaded_file.id}")
    print(f"作成した Batch ID: {batch.id}")
    print(f"状態確認: python src/batch_demo.py show {batch.id}")


def show_batch_status(batch_id: str | None) -> None:
    """
    show:
    Batch Job の現在の状態を確認する。
    完了前なら進捗確認、完了後なら output_file_id や error_file_id の確認に使う。
    """
    client = build_client()
    target_batch_id = batch_id or read_latest_batch_id()
    if not target_batch_id:
        raise RuntimeError(
            "batch_id が見つかりません。引数で指定するか output/latest-batch.json を作成してください。"
        )

    batch = client.batches.retrieve(target_batch_id)
    print(f"Batch ID: {batch.id}")
    print(f"status: {batch.status}")
    print(f"endpoint: {batch.endpoint}")
    print(f"input_file_id: {batch.input_file_id}")
    print(f"output_file_id: {batch.output_file_id or 'まだ未生成'}")
    print(f"error_file_id: {batch.error_file_id or 'なし'}")

    if batch.request_counts:
        print(
            "request_counts: "
            f"total={batch.request_counts.total}, "
            f"completed={batch.request_counts.completed}, "
            f"failed={batch.request_counts.failed}"
        )


def download_batch_results(batch_id: str | None) -> None:
    """
    download:
    Batch の結果ファイルをダウンロードし、見やすい JSON に整形して保存する。
    成功分と失敗分を別ファイルで確認できるようにする。
    """
    client = build_client()
    target_batch_id = batch_id or read_latest_batch_id()
    if not target_batch_id:
        raise RuntimeError(
            "batch_id が見つかりません。引数で指定するか output/latest-batch.json を作成してください。"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    batch = client.batches.retrieve(target_batch_id)
    print(f"現在の status: {batch.status}")

    if not batch.output_file_id and not batch.error_file_id:
        print("まだ取得できるファイルがありません。しばらく待ってから再実行してください。")
        return

    if batch.output_file_id:
        # 生の output ファイルを保存し、あとで説明しやすいように整形版も作る。
        output_text = download_file_text(client, batch.output_file_id)
        raw_output_path = OUTPUT_DIR / f"{batch.id}-output.jsonl"
        raw_output_path.write_text(output_text, encoding="utf-8")
        print(f"成功結果を保存しました: {raw_output_path}")

        parsed = []
        for line in output_text.splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            parsed.append(
                {
                    "custom_id": record.get("custom_id"),
                    "status_code": record.get("response", {}).get("status_code"),
                    "text": extract_text(record),
                    "response_id": record.get("response", {}).get("body", {}).get("id"),
                }
            )

        parsed_output_path = OUTPUT_DIR / f"{batch.id}-results.json"
        parsed_output_path.write_text(
            json.dumps(parsed, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"見やすい整形結果を保存しました: {parsed_output_path}")

    if batch.error_file_id:
        # 失敗したリクエストは別ファイルになるので、講義ではここも見せると理解しやすい。
        error_text = download_file_text(client, batch.error_file_id)
        raw_error_path = OUTPUT_DIR / f"{batch.id}-errors.jsonl"
        raw_error_path.write_text(error_text, encoding="utf-8")
        print(f"エラー結果を保存しました: {raw_error_path}")


def download_file_text(client: OpenAI, file_id: str) -> str:
    """Files API からテキストファイルの中身を取得する。"""
    response = client.files.content(file_id)
    return response.text


def extract_text(record: dict[str, Any]) -> str | None:
    """Responses API の返り値から表示しやすい本文を取り出す。"""
    body = record.get("response", {}).get("body")
    if not body:
        return None

    output_text = body.get("output_text")
    if isinstance(output_text, str) and output_text:
        return output_text

    texts: list[str] = []
    for item in body.get("output", []):
        for part in item.get("content", []):
            if part.get("type") == "output_text" and isinstance(part.get("text"), str):
                texts.append(part["text"])

    return "\n".join(texts) if texts else None


def read_latest_batch_id() -> str | None:
    """最後に作成した batch_id を保存ファイルから読む。"""
    if not LATEST_BATCH_PATH.exists():
        return None

    latest = json.loads(LATEST_BATCH_PATH.read_text(encoding="utf-8"))
    return latest.get("batch_id")


def print_usage() -> None:
    print("使い方:")
    print("  python src/batch_demo.py prepare")
    print("  python src/batch_demo.py submit")
    print("  python src/batch_demo.py show <batch_id>")
    print("  python src/batch_demo.py download <batch_id>")


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else None
    argument = sys.argv[2] if len(sys.argv) > 2 else None

    if command == "prepare":
        prepare_batch_input()
    elif command == "submit":
        submit_batch()
    elif command == "show":
        show_batch_status(argument)
    elif command == "download":
        download_batch_results(argument)
    else:
        print_usage()
        return 1

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)
