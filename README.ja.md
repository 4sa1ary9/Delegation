<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/banner-light.svg">
    <img alt="Delegation · Ghostty と Herdr TUI で開発タスクを委任" src=".github/assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/4sa1ary9/Deleggation/releases"><img alt="Releases" src="https://img.shields.io/badge/GitHub-Releases-2E407D?style=flat-square&amp;logo=github"></a>
  <img alt="macOS" src="https://img.shields.io/badge/macOS-111111?style=flat-square&logo=apple&logoColor=white">
  <img alt="Ghostty" src="https://img.shields.io/badge/Ghostty-111111?style=flat-square">
  <a href="#herdr-tui"><img alt="Herdr TUI" src="https://img.shields.io/badge/Herdr-TUI-087F78?style=flat-square"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
</p>

<p align="center">
  <a href="README.md">简体中文</a> &nbsp;·&nbsp; <a href="README.en.md">English</a> &nbsp;·&nbsp; <b>日本語</b>
</p>

<p align="center">
  <a href="#ダウンロードとインストール">ダウンロードとインストール</a> ·
  <a href="#herdr-tui">Herdr TUI</a> ·
  <a href="CHANGELOG.md">変更履歴</a> ·
  <a href="#クイックスタート">クイックスタート</a> ·
  <a href="#実際の使い方">実際の使い方</a> ·
  <a href="#続行と引き継ぎ">続行と引き継ぎ</a> ·
  <a href="#権限とプライバシー">権限とプライバシー</a> ·
  <a href="#制限">制限</a> ·
  <a href="#パッケージとリリース">パッケージとリリース</a>
</p>

---

**Delegation** はコーディング作業を別のアシスタントに依頼するためのツールです。Codex、Claude Code、OpenCode、Antigravity が実際のターミナルで動作し、質問と回答が依頼元に戻ります。元のセッションにも直接アクセスできます。

たとえば Claude Code に実装を任せ、Codex に差分をレビューしてもらえます。必要なときはいつでもタブを開き、自分で操作を引き継げます。

> [!WARNING]
> 信頼できるプロジェクトでのみ実行してください。標準の作業モードでは Claude Code と Antigravity が権限確認を省略し、OpenCode が操作を自動承認します。

## ダウンロードとインストール

| 配布形態 | 必要条件 | 入手方法 |
| :-- | :-- | :-- |
| **Release の tar.gz** | macOS、Ghostty または Herdr TUI、Python 3.10+ | [Releases](https://github.com/4sa1ary9/Deleggation/releases) |
| **Git クローン** | 上記に加えて Git | `git clone https://github.com/4sa1ary9/Deleggation.git` |

開始前に確認してください：

- 既定は [Ghostty](https://ghostty.org/) です。[Herdr TUI](https://herdr.dev/tui/) だけでも利用できます。事前に起動してください。
- `python3 --version` が 3.10 以上。
- 使う CLI（`codex`、`claude`、`opencode` v2、`agy`）がインストール・ログイン済みで、利用するターミナル のシェルの `PATH` から実行できる。
- `~/.local/bin` が `PATH` に含まれている。含まれていない場合は、次の行を `~/.zshrc` に追加してターミナルを開き直します：

  ```bash
  export PATH="$HOME/.local/bin:$PATH"
  ```

### インストール

[Releases](https://github.com/4sa1ary9/Deleggation/releases) の Assets からダウンロードします。未公開の場合は下の Git 手順を使ってください。0.2.0 の例です。

```bash
mkdir -p "$HOME/.skills"
tar -xzf "$HOME/Downloads/delegation-0.2.0.tar.gz" -C "$HOME/.skills"
"$HOME/.skills/delegation-0.2.0/scripts/install.sh"
```

**Git クローン**：

```bash
git clone https://github.com/4sa1ary9/Deleggation.git
cd Deleggation
./scripts/install.sh
```

インストーラーはシンボリックリンクだけを作成し、何度実行しても同じ結果になります。各 Agent のスキル探索ディレクトリにも公開する場合は `--with-skill-links` を付けます：

```bash
./scripts/install.sh --with-skill-links
```

| パス | 参照先 | 作成タイミング |
| :-- | :-- | :-- |
| `~/.skills/delegation` | このリポジトリまたは展開先 | 常時 |
| `~/.local/bin/codex-worker` など 4 コマンド | `~/.skills/delegation/bin/*-worker` | 常時 |
| `~/.agents/skills/delegation`、`~/.claude/skills/delegation`、`~/.gemini/config/skills/delegation` | `~/.skills/delegation` | `--with-skill-links` 指定時のみ |

インストーラーはリンクの競合を事前に確認します。既存のファイルを移動する前に内容を確認してください。

### アップグレード

- **Git クローン**：`git -C <リポジトリ> pull --ff-only`。シンボリックリンクは同じディレクトリを指したままなので再インストールは不要です。リポジトリを移動した場合や入口を追加した場合は `./scripts/install.sh` を再実行します。
- **Release の tar.gz**：旧バージョンのアンインストーラーを実行してから、新しいバージョンを展開してインストールします：

  ```bash
  ~/.skills/delegation/scripts/uninstall.sh
  # 展開した新しいバージョンのディレクトリから次の行を実行します
  ./scripts/install.sh --with-skill-links
  ```

アップグレードで置き換えるのはシンボリックリンクだけです。`~/.local/state/` のセッション追跡状態は保持されます。

### アンインストール

ソースディレクトリで `./scripts/uninstall.sh` を実行します（`~/.skills/delegation/scripts/uninstall.sh` でも可）。このスクリプトは、このリポジトリまたは `~/.skills/delegation` を指したままのインストール用シンボリックリンクだけを削除します。リポジトリ本体、他のファイル、各 CLI のネイティブ履歴、状態ディレクトリは削除しません。シンボリックリンクでないものや別の場所を指すリンクはスキップします。

## クイックスタート

コマンドが使えるか確認します：

```bash
for w in codex claude opencode agy; do "$w-worker" --list --limit 1; done
```

プロジェクトのディレクトリで実行します。worker が元のセッション ID を標準エラー出力に表示し、応答を待ちます。

```bash
codex-worker --scene plan "$PWD" "セッション検索の実装案を 2 つ挙げ、コストを比較する"
```

長いタスクは `-` で標準入力から渡します：

```bash
opencode-worker --scene work "$PWD" - <<'TASK'
指定モジュールに合意済みのインターフェースを実装し、変更点と検証結果を列挙する。
TASK
```

- 初めて AppleScript で Ghostty を制御するとき、macOS が Automation の許可を尋ねます。許可してください。
- 待機中は約 1 分ごとに経過時間と直近のツール名を stderr に出力し、stdout の最終行に `SESSION_ID=...` を残します。
- 既定のタイムアウトは 1800 秒です（`--timeout` で変更）。タイムアウト後もプロセスは残ります。セッション ID があれば `--watch` または `--wait` で続行できます。
- すべての引数は `*-worker --help` で確認できます。入口ごとのモデルと権限の指定は[ドキュメント](#ドキュメント)を参照してください。

## Herdr TUI

`herdr` を起動したまま、任意のターミナルからプロジェクト内で次のコマンドを実行します。[Herdr TUI のソケット API](https://herdr.dev/tui/docs/socket-api/) を使用し、0.9.5 でテストしています。Herdr.app と hc は不要です。

```bash
codex-worker --terminal herdr --scene review "$PWD" "変更による不具合を確認してください"
```

- Git リポジトリ内のサブディレクトリと worktree は同じワークスペースを使います。タスクごとに CLI、シーン、ディレクトリ名を付けたタブを開きます。Git 外では実パスでまとめます。
- `HERDR_PANE_ID` はペインの位置、`SESSION_ID` は会話の再開に使います。実行中の会話は元の端末で続きます。`--new-window` は Ghostty 専用です。
- ディレクトリの信頼は既定で手動承認です。すべての作業ディレクトリを信頼する場合は `~/.config/delegation/folder-trust` に `all` と書きます。Herdr では 4 種類の worker が新規起動時と CLI の再起動を伴う再開時にこの設定を使います。ファイルを削除すると以後の自動承認を停止できます。各 CLI が保存した信頼設定は残ります。
- 起動時に前面のプロセス、ペイン、作業ディレクトリと表示中のメニューを照合し、識別できたディレクトリの信頼だけを一度承認します。画面の内容は保存しません。`TRUST_SUBMITTED` はキーの送信を示します。元のタスクを待ってください。`ACTION=ASK_USER` が出た場合はペインを確認します。省略されたパス、不明な選択肢、ログイン、フック、ツール権限、単独の Ghostty は手動で対応します。
- `--watch` や `--status` が `BLOCKED` を返した場合は元のペインを確認します。`NEEDS_INPUT` のときだけ ID を指定して回答してください。端末の状態だけでは完了を判定しません。
- 新規セッションの既定は Ghostty です。`DELEGATION_TERMINAL=herdr` を設定するか、`~/.config/delegation/terminal` に `herdr` と書きます。`--terminal` が優先されます。接続に失敗した場合は別の端末で再実行しません。

## 実際の使い方

リード側のアシスタントが目標、トレードオフ、検証を担います。小さな修正、原因が特定できた不具合、インターフェース確認を頻繁に往復するタスクは通常そのまま行います。ユーザーがツールを指定した場合はそれに従います。2 つのアシスタントが同時にコードを書くときは、作業ディレクトリを分けて同じファイルを上書きしないようにします。

| シーン | 使う場面 | リード側の検証方法 |
| :-- | :-- | :-- |
| [plan](scenes/plan.md) | 元の要件・背景・制約だけを渡して独立に案を出す | 食い違いをコードとデータで確認する |
| [consult](scenes/consult.md) | 既存案に設計と具体的な疑問を添えて評価する | 実際の利用経路で採用可否を判断する |
| [work](scenes/work.md) | インターフェース、範囲、受け入れ条件が明確な実装 | 変更と新規ファイルを確認し、重要な検証を自分で再実行する |
| [review](scenes/review.md) | 読み取り専用のレビュー。初回は全体、2 回目は焦点を絞って再確認 | 再現経路を確認し、同原因の問題をまとめ、最大 2 ラウンド |
| [research](scenes/research.md) | 読み取り専用の技術調査、実装比較、論文の確認 | 一次資料、バージョン、適用条件、証拠の不足を確認する |
| 省略 | 通常の相談やカスタムタスク | タスクの合意に沿って検証する |

```bash
claude-worker --scene plan "$PWD" "セッション検索の実装案を 2 つ挙げ、コストを比較する"
agy-worker --scene consult "$PWD" "既存サイドバーの空状態と操作経路を評価する"
opencode-worker --scene work "$PWD" - <<'TASK'
指定モジュールに合意済みのインターフェースを実装し、変更点と検証結果を列挙する。
TASK
codex-worker --scene review "$PWD" "未コミットの変更を確認し、特にキャンセルと再開を見る"
opencode-worker --scene research "$PWD" "ローカルのバージョンと公式ドキュメントを照合し、セッション再開の実装を出典付きで調べる"
```

- **案の比較**：同じ要件を別々のツールに渡して独立に `plan` させ、食い違いをリード側で確かめます。
- **実装と独立レビュー**：1 つの worker が `work` を終えたら、別のツールで `review` し、必要なら番号付きで 1 回だけ再確認します。
- **読み取り専用の調査**：`opencode-worker --scene research` でバージョンや実装を調べ、再確認できる出典を求めます。
- **手動操作**。元のタブで進捗を確認します。直接回答した後は `--status` で確認し、二重送信を防いでください。

新規の読み取り専用シーンでは、Codex は既定で read-only、Claude は plan になります。他の CLI は元の権限のまま、タスク説明で動作を制限します。シーン実行の前後で Git HEAD、変更済み・未追跡ファイルの状態・サイズ・更新時刻を比較します。レビューには変更ファイル一覧を添え、100 件を超える場合は完全な一覧を確認するよう案内します。読み取り専用中の変更は人手の編集や別プロセスによる場合があります。Git 管理外では検査を省略し、ディレクトリ全体を再帰的に走査しません。無視されたファイル、外部状態、検査前に元へ戻した変更は検出できません。

## 続行と引き継ぎ

```bash
claude-worker --list "$PWD" --limit 10
claude-worker --status "$id"
claude-worker --wait "$id" --timeout 1800 -o result.md
claude-worker --watch "$id"
claude-worker --reply "$id" --question-id "$qid" "2 番目を選択"
claude-worker --resume "$id" "$PWD" "修正済みの問題を元の番号で再確認する"
claude-worker --last "$PWD" "境界ケースをもう 1 つ補う"
```

- 新しいタスクと回答は `-` で標準入力から読めます。起動直後に ID を stderr へ出し、待機中は約 1 分ごとに経過時間と直近のツール名を報告します。stdout の最終行は `SESSION_ID=...` です。
- `--list` はネイティブ履歴を表示します。`--last` はこの worker が管理し、ディレクトリが一致するセッションに限ります。ID が分かっている場合は `--resume` を使い、作業ディレクトリが一致している必要があります。実行中のセッションは自動で再起動せず、権限も切り替えません。元のタブを閉じた後は、必要に応じて制限した引数を明示します。
- [Skill の監視手順](SKILL.md#本机委派期间持续监听)に従って `--watch` をバックグラウンドで動かします。1 回の呼び出しは未配信の質問、リマインダー、ターン終了のいずれか 1 件を返します。質問やリマインダーを受け取ったら、すぐに次の監視を付けます。同一ターンの配信・送信記録に保存するのは ID だけで、本文はネイティブセッションから読みます。監視プロセスが終了しても付け直せます。常駐サービスはありません。
- `--status` は配信済みも含めてすべての未回答の質問とリマインダーを確認できます。`--wait` は最初の質問または最終結果まで待ち続けます。どちらも起動コマンドも監視イベントを消費せず、`SESSION_ID` と `QUESTION_ID` または `MESSAGE_ID` で重複を除きます。終了後、未回答の質問は確認用に `EXPIRED_QUESTION_ID` と表示されます。各セッションが追跡するのは直近の委譲だけです。
- `--reply` に `--question-id` を付けると、その回答が確認されるまで待ってから戻り、元の監視を保ちます。ID を省略できるのは未回答の質問が 1 件だけのときで、従来の待機動作を引き継ぎます。正確に選べない複数の入力フォーム、期限切れの質問、元プロセスの識別不一致では停止します。送信が未確認のときは元のタブを確認し、二重投稿を避けます。
- `--new-window` は新しい CLI 用に新しいウィンドウを開きます。`--close` は正常終了し、元のプロセスがまだアイドルだと確認できたときだけ閉じようとします。タイムアウト、質問中、ビジー状態では現場を残します。`--skills` はローカルのスキルを一覧します。
- 保存済みの起動引数は続行に使われ、TUI 内で一時的に変えた設定は追跡しません。引数のない古い記録では実行中のタブを安全に再利用できません。閉じた旧セッションを初めて続行するときは、制限した権限を明示してください。

| 終了コード | 意味と次の行動 |
| :-- | :-- |
| 0 | STATUS を確認：BLOCKED / RUNNING、COMPLETE、REPLIED、監視が返す NEEDS_INPUT / MESSAGE |
| 1 | 実行失敗、中断、回答未確認、または QUOTA。上限はユーザーに伝え、同じセッション・設定で 5 分間は再試行しない |
| 2 | 引数、ディレクトリ、シーンのラウンド数、セッションが条件を満たさない |
| 3 | CHANGED。まず作業ツリーの変化を確認する |
| 5 | 自己委譲または入れ子の委譲を遮断 |
| 20 | 起動、`--wait`、`--status` が NEEDS_INPUT に到達。質問と ID を読む |
| 21 | BUSY。元のタスクを確認または待機し、再送しない |
| 124 | TIMEOUT。元のプロセスは残ります。セッション ID があれば `--status`、なければ元のペインを確認してください |

## 権限とプライバシー

### システムと CLI の権限

Ghostty は macOS のオートメーションを利用し、初回に許可を求めることがあります。Herdr TUI はローカルの Unix ソケットを利用します。端末を操作できるため、ソケットは公開しないでください。いずれも既存の CLI アカウントを使用します。

各 worker は対応する CLI 自身の権限モデルを引き継ぎます：

| 入口 | 既定の権限 | 読み取り専用シーン（plan / consult / review / research） | 調整方法 |
| :-- | :-- | :-- | :-- |
| `codex-worker` | `-s workspace-write -a never` | 既定で `read-only` | `--readonly`、`--full`、`-s`、`-a`、`-m` |
| `claude-worker` | `--permission-mode bypassPermissions` | 既定で `plan` | `--permission-mode`、`-m` |
| `opencode-worker` | `--auto` を有効化 | タスク説明と Git 変化の報告のみで、サンドボックスではない | `--no-auto` |
| `agy-worker` | `--dangerously-skip-permissions` | タスク説明と Git 変化の報告のみで、サンドボックスではない | `--mode plan`、`-m`、`-e` |

権限は各 CLI の設定に従います。OpenCode と Antigravity の読み取り専用シーンは指示と事後確認に依存します。差分とコミット履歴を確認してください。

### ローカルデータ

- **アカウント、クラウドサービス、テレメトリーはありません。** worker 自身はネットワークにアクセスせず、モデル通信も中継しません。プロンプトと応答は各 CLI が設定済みのサービスへ直接送り、その CLI とサービス提供者のプライバシー条件に従います。
- **ネイティブのセッションデータは読み取り専用です。** 入口に応じて、Codex の `~/.codex/`（rollout、`state_5.sqlite`、`config.toml`）、Claude Code の `~/.claude/projects/`、OpenCode の `~/.local/share/opencode/opencode.db`（v2）とローカル OpenCode API、Antigravity の `~/.gemini/antigravity-cli/` を読みます。`--skills` は各 CLI のスキルディレクトリと Codex のプラグイン設定を読みます。Vibe Island のターミナル記録（例：`~/.claude/sessions/<pid>.json`）があれば、本人確認のためセッション ID を読み、なければスキップします。
- **状態と Git スナップショット。** 状態は `~/.local/state/<worker>/<SESSION_ID>.json` と同階層の `.locks/` に、セッション単位のファイルロックとアトミック置換で保存されます。保存するのは実行メタデータ、起動設定、イベント ID、プロセス・タブ情報、必要な Git 状態（HEAD、変更パス、サイズ、更新時刻）で、会話本文は複製しません。シーン実行の前後の Git 状態は変化検査に使われます。
- **一時起動ファイル。** 起動時にプロンプトと起動スクリプトをシステムの一時ディレクトリへ置き、セッションを識別した後に削除します。最終回答をファイルへ書くのは `-o` を明示したときだけです。
- **秘密情報を保存しません。** 本ツールは各 CLI の API キーやログイン情報を読み取り・保存しません。

## 制限

- **macOS 用**。zsh および各 CLI の macOS 用データディレクトリを使用します。リモート環境は [SSH ガイド](guides/remote.md) を参照してください。
- **CLI のローカル形式に追従。** 新規セッションの識別、履歴一覧、質問解析は各 CLI の JSONL/SQLite/ログ形式を読みます。CLI の更新で形式が変わると worker の更新が必要になる場合があります。`--list` は CLI が既に持っているローカルデータだけを反映します。
- **対話型ターミナルに依存。** CLI は ターミナル のシェルの `PATH` から使え、ログイン済みである必要があります。初回起動は CLI の承認、Hook、ディレクトリ信頼の確認、権限ダイアログで止まることがあり、ユーザーが ターミナル のタブで対応します。タイムアウトや中断で元のプロセスを終了せず、タブの自動回収も保証しません。
- **監視**。`--watch` は一度に一件のイベントまたは結果を返します。イベントの後は再実行し、中断後は `--status` で確認します。対象は直近の依頼だけです。
- **読み取り専用と検査はセキュリティ境界ではありません。** Git 検査は作業ディレクトリの状態メタデータを比較するだけで、同時編集、別プロセス、変更を元に戻す操作で回避され得ます。無視されたファイル、サブモジュールの外部状態、作業ディレクトリ外の変化は対象外です。OpenCode と Antigravity の読み取り専用は主にタスク説明に依存します。結果はリード側で検証してください。
- **質問と回答の扱いには限界。** 解析できる質問形式のみを扱います。正確に選べない複数フォーム、期限切れの質問、pid やタブの識別不一致、回答未確認では停止し、元のタブを確認するよう求めます。むやみに再送しないでください。
- **並列書き込みはディレクトリを分ける。** 同じ作業ディレクトリで複数の書き込み worker を動かすと互いに上書きする可能性があります。並列の書き込みは別々の作業ディレクトリで行ってください。

## パッケージとリリース

リリース対象のコミットで以下を実行します。コミット済みのファイルだけが `dist/delegation-0.2.0.tar.gz` に含まれます。

```bash
python3 -B -m unittest discover -s tests
./scripts/package.sh 0.2.0 HEAD
```

`v0.2.0` のようなタグをプッシュすると、[リリースワークフロー](.github/workflows/release.yml) が macOS でアーカイブを作成し、展開した内容をテストします。成功すると添付ファイル付きの下書きが作成されます。内容を確認してから公開してください。

## ドキュメント

- [delegation Skill](SKILL.md)：役割選択、監視、返信、受け入れの流れ（中国語）
- ローカル入口：[Codex](guides/codex.md) · [Claude Code](guides/claude.md) · [OpenCode](guides/opencode.md) · [Antigravity](guides/agy.md)（中国語）
- [SSH リモートガイド](guides/remote.md)
- シーン：[plan](scenes/plan.md) · [consult](scenes/consult.md) · [work](scenes/work.md) · [review](scenes/review.md) · [research](scenes/research.md)（中国語）
