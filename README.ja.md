<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/banner-light.svg">
    <img alt="Delegation · 複数の Agent に開発を依頼" src=".github/assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/4sa1ary9/Delegation/releases"><img alt="Releases" src="https://img.shields.io/badge/GitHub-Releases-2E407D?style=flat-square&amp;logo=github"></a>
  <img alt="macOS" src="https://img.shields.io/badge/macOS-111111?style=flat-square&logo=apple&logoColor=white">
  <img alt="Linux" src="https://img.shields.io/badge/Linux-111111?style=flat-square&logo=linux&logoColor=white">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
</p>

<p align="center">
  <a href="README.md">简体中文</a> &nbsp;·&nbsp; <a href="README.en.md">English</a> &nbsp;·&nbsp; <b>日本語</b>
</p>

Claude Code で機能を実装したら、そのまま Codex にレビューを頼めます。

> 今回の変更を Codex にレビューしてもらって。タスクをキャンセルしてプロジェクトを開き直したときに、続きから再開できるか確認してほしい。

**Delegation** が Codex の対話セッションを開き、質問とレビュー結果を Claude Code に返します。実行中は直接やり取りできます。正常終了後にアイドル状態のタブは自動で閉じ、後から元の会話を再開できます。OpenCode と Antigravity にも対応しています。

## インストール

### AI に依頼する

コマンドを実行できる AI に、次の文章をコピーして渡してください。

```text
Delegation をインストールしてください。まずリポジトリのインストール手順を読んでください。
https://raw.githubusercontent.com/4sa1ary9/Delegation/main/INSTALL.md
GitHub Release を優先してください。インストール後に Skill と 4 つのコマンドを確認し、使える Agent を教えてください。
```

### 手動でインストールする

macOS または Linux、Python 3.10 以上、Git が必要です。[動作条件](docs/guide.ja.md#ダウンロードとインストール)を確認し、[delegation-0.3.0.tar.gz](https://github.com/4sa1ary9/Delegation/releases/download/v0.3.0/delegation-0.3.0.tar.gz) を「ダウンロード」フォルダに保存してから、ターミナルで次のコマンドを実行してください。

```bash
base="$HOME/.local/share/delegation"
mkdir -p "$base" &&
tar -xzkf "$HOME/Downloads/delegation-0.3.0.tar.gz" -C "$base" &&
"$base/delegation-0.3.0/scripts/install.sh" --with-skill-links
```

パッケージには Skill と 4 つのコマンドが含まれます。使う Agent にだけログインしてください。旧版をお使いの方は[アップグレード手順](docs/guide.ja.md#アップグレード)をご覧ください。

## 使ってみる

プロジェクトのディレクトリで次のコマンドを実行すると、Codex が未コミットの変更をレビューします。

```bash
~/.local/bin/codex-worker --scene review "$PWD" "今回の変更で発生しそうな不具合と再現手順を教えてください。"
```

> [!WARNING]
> 信頼できるプロジェクトでのみ実行してください。既定の作業モードでは Claude Code と Antigravity が権限確認を省略し、OpenCode が操作を自動承認します。[権限の詳細](docs/guide.ja.md#権限とプライバシー)をご確認ください。

[使い方](docs/guide.ja.md) · [セッションの再開](docs/guide.ja.md#続行と引き継ぎ) · [アンインストール](docs/guide.ja.md#アンインストール) · [変更履歴](CHANGELOG.md) · [MIT ライセンス](LICENSE)
