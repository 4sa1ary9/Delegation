# Codex 本机委派

使用 `codex-worker`，通用参数见 [本机调用](../SKILL.md#本机调用)。

- 默认 `-s workspace-write -a never`，纯审查可用 `--readonly`，需要网络、浏览器或电脑操作时按授权用 `--full`。新建的只读场景默认 read-only。
- `-m <model>` 指定模型，未指定时沿用 Codex 配置。技能用 `$name`。首次任务末尾会附带一条随机委派标记以识别新会话。
- 启动迟迟没有记录时检查原终端是否等待 Hooks 审阅等用户确认，交给用户本人处理。

## 主助手如何接收 Codex 的提问

拿到 `SESSION_ID` 后按 [持续监听](../SKILL.md#本机委派期间持续监听) 操作。以下命令分次调用，`id` 和 `qid` 分别取自输出的 `SESSION_ID` 和 `QUESTION_ID`。

```bash
codex-worker --watch "$id"
codex-worker --status "$id"
codex-worker --reply "$id" --question-id "$qid" "仅改授权范围内的文件"
```

Codex 提问后可能继续工作。工具返回的 `accepted: true` 表示已受理提问。每个 `QUESTION_ID` 对应一次提问调用，同组多问一起答。异步回复会在原标签页附上 `[delegation-reply:…]`，看到该标记或原生结构化回答后，worker 才将对应问题移出待答列表。手动输入的普通文字没有标记，人工接管后先核对原标签页。权限弹窗仍需在原界面处理。
