# High-Level Design (HLD)

## 1. はじめに (Introduction)
本ドキュメントは、Apple Silicon Mac向け音声文字起こしアプリケーションのアーキテクチャ概要を記述します。CRDに基づき、システムの全体像、主要コンポーネント、およびデータフローを定義します。

## 2. システムアーキテクチャ (System Architecture)

本システムは、ユーザーインターフェース層、アプリケーションロジック層、および推論エンジン層の3層構造を採用します。

```mermaid
graph TD
    User[ユーザー] -->|操作| GUI["GUI Layer (CustomTkinter)"]
    GUI -->|イベント| Logic[Application Logic / Controller]
    Logic -->|バッチ単位で設定を固定して起動| Worker[Worker Process]
    Worker -->|話者分離ON時のみ| Diarizer["Speaker Diarization (mlx-audio / Nemotron)"]
    Worker -->|APIコール| Engine["Inference Engine (mlx-whisper)"]
    Diarizer -->|GPU計算| Hardware[Apple Silicon GPU/NPU]
    Engine -->|GPU計算| Hardware
    Diarizer -->|話者区間| Worker
    Engine -->|テキスト・区間・単語時刻| Worker
    Worker -->|結果キュー| Logic
    Logic -->|ファイル書き込み| FileSystem[File System]
    Logic -->|状態・結果更新| GUI
```

## 3. 主要コンポーネント (Key Components)

### 3.1 GUI Layer (Presentation)
*   **役割**: ユーザーからの入力を受け付け、処理状況と結果を表示する。
*   **技術**: `customtkinter`
*   **機能**:
    *   ファイル選択ダイアログの表示
    *   処理開始トリガー
    *   「Timestamps」（初期値ON）と「Speaker Diarization (up to 8)」（初期値OFF）の出力オプション
    *   ログ・ステータス表示 (Logsタブ) と結果表示 (Resultタブ)
    *   エラーメッセージのポップアップ表示

### 3.2 Application Logic (Controller)
*   **役割**: GUIとバックエンド処理の橋渡しを行う。
*   **機能**:
    *   入力値の検証 (ファイルパスの存在確認など)
    *   ワーカープロセス管理 (UIフリーズ防止と停止ボタンによる中断)
    *   バッチ開始時の出力オプション固定と設定の保存・復元
    *   結果の保存先決定とResultタブへの表示（話者付き > タイムスタンプ付き > 通常の優先順）
    *   例外処理とユーザーへのフィードバック

### 3.3 Inference Engine (Backend)
*   **役割**: 音声データをテキストに変換する。
*   **技術**: `mlx-whisper` (OpenAI Whisper V3 model)
*   **機能**:
    *   モデルのロード (初回は自動ダウンロード)
    *   音声の前処理 (FFmpeg利用)
    *   推論実行 (Apple Silicon最適化)
    *   区間タイムスタンプの出力、および話者分離ON時の単語タイムスタンプの出力

### 3.4 Speaker Diarization Engine (Backend)
*   **役割**: 録音内の発話区間を最大8人の匿名話者に分類する。
*   **技術**: `mlx-audio` と `mlx-community/Nemotron-3-Diarization-8bit`
*   **機能**:
    *   話者分離ON時のみモデルを遅延ロード (初回は自動ダウンロード)
    *   16 kHz・モノラル音声を5秒単位でストリーミング処理し、同一録音内で話者キャッシュを維持
    *   遅延して返る絶対時刻の話者区間を収集し、録音末尾のバッファも最後に処理
    *   処理後にモデルを解放してからWhisperを実行
    *   Whisperの単語タイムスタンプと話者区間の重複時間から、発話テキストに `Speaker N` を付与

### 3.5 File System (Storage)
*   **役割**: 入力音声の読み込みと、結果テキストの保存。
*   **機能**:
    *   音声ファイルの読み込み
    *   `.txt` ファイルの書き出し (UTF-8エンコーディング、常に出力)
    *   Timestamps ON時の `.timestamps.txt` の書き出し
    *   話者分離ON時の `.speakers.txt` の書き出し

## 4. データフロー (Data Flow)

1.  **入力**: ユーザーがGUIで音声ファイル (`.mp3` 等) を選択。
2.  **トリガー**: 「Start Transcription」ボタン押下。Timestamps・話者分離の設定をバッチ単位で固定する。
3.  **処理**:
    *   メインプロセスからワーカープロセスを起動。
    *   話者分離ONの場合、音声を16 kHz・モノラルへデコードし、Nemotronで話者区間を推定する。
    *   `mlx-whisper` が音声を読み込み、GPUを使用して推論を実行する。話者分離ONの場合は単語タイムスタンプも取得する。
    *   話者分離ONの場合、単語ごとに重複時間が最も長い話者を対応付ける。判定できない部分は `Unknown` とする。
4.  **出力**:
    *   推論結果のテキストデータと区間タイムスタンプを結果キューで受け取る。
    *   入力ファイルと同じディレクトリに同名の `.txt` ファイルを作成し、テキストを書き込む。
    *   Timestamps ONの場合、`[HH:MM:SS - HH:MM:SS] テキスト` 形式で `.timestamps.txt` を書き込む。
    *   話者分離ONの場合、`[HH:MM:SS - HH:MM:SS] Speaker N: テキスト` 形式で `.speakers.txt` を書き込む。
5.  **フィードバック**: 完了メッセージまたはエラー詳細をGUIに表示し、最も詳細な結果をResultタブに表示する。

## 5. 技術スタック (Technology Stack)

| カテゴリ | 技術 | 備考 |
| :--- | :--- | :--- |
| **言語** | Python 3.8+ | |
| **GUIフレームワーク** | CustomTkinter | モダンなUIコンポーネント |
| **MLライブラリ** | mlx-whisper | Apple MLXフレームワークベース |
| **話者分離ライブラリ** | mlx-audio 0.6.10 | ソース実行時はMLX 0.32.4以上が必要 |
| **モデル** | whisper-large-v3 | mlx-community版 |
| **話者分離モデル** | Nemotron 3 Diarization (8-bit) | 最大8話者、OpenMDW 1.1、初回ダウンロード約107MB |
| **音声処理** | FFmpeg | システムにインストール済みであること |
| **パッケージ管理** | uv | 高速な依存関係解決 |

## 6. 制約事項 (Constraints)
*   Apple Silicon (Mシリーズチップ) 搭載のMacでのみ動作保証。
*   初回実行時に数GB単位のモデルダウンロードが発生するため、インターネット接続が必要。
*   話者分離の初回利用時は、Whisperとは別に話者分離モデルのダウンロードが必要。モデル重みはアプリに同梱しない。
*   話者番号は録音内の匿名ラベルであり、実名識別や別録音との照合は行わない。
*   8話者は区別可能な上限であり、精度保証ではない。雑音・同時発話・声質の近い話者では誤判定や統合が起こり得る。
