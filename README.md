# Source Note Audit

A small, offline linter for research notes. Check that every `[@source-key]` in your Markdown notes points to a source defined in your evidence manifest. Use it before exporting notes or handing a draft to a reviewer.

## Quick start

Python 3.10+; standard library only.

```console
python source_note_audit.py --manifest examples/manifest.json --notes examples/notes --as-of 2026-12-05
python -m unittest discover -s tests -v
```

The included manifest, notes, and links illustrate fictional research only. A clean example yields:

```json
{
  "as_of": "2026-12-05",
  "files_checked": 1,
  "sources_defined": 2,
  "issues": []
}
```

### Manifest and references

The manifest is a UTF-8 JSON array. Each source has these fields:

```json
{"key":"paper-01","title":"Sample paper","url":"https://example.org/paper","published":"2026-06-12"}
```

Keys are case-sensitive ASCII letters, digits, underscores, dots, or hyphens and must begin with a letter or digit. Put one `[@key]` marker per citation, for example `See [@paper-01].` This is intentionally not a full Markdown or Pandoc citation parser: it recognizes literal markers outside fenced code blocks (including in inline text and inline code); it does not interpret citation lists. URLs are checked for basic structure only. It does not fetch URLs or verify claims.

Specify `--as-of YYYY-MM-DD` for reproducible review; otherwise the tool uses the current UTC date. Reports use relative note paths and 1-based physical line numbers. For manifest-level and unreadable-file findings, the line is `0`. The scan ignores symbolic links under the notes directory and does not traverse them. It reads the manifest you explicitly supply. Exit codes: **0** no issues, **1** findings in the report, **2** unusable inputs or CLI syntax.

If the manifest is meant for this directory alone, add `--report-unused` to flag each defined key that no scanned note cites. This check is off by default, since a shared manifest may support other directories. Like other findings, `unused_source` returns exit code **1**. If a scanned note cannot be read, the tool reports the unreadable file and suppresses unused-source findings rather than guessing. Skipped symlink entries and citations inside fenced blocks do not count as citations.

## 中文说明

离线检查 Markdown 研究笔记中的 `[@来源键]` 能否在 JSON 来源清单中找到对应项，同时检查重复来源键、无效字段及晚于核查日期的发布日期。无需第三方库，不会打开来源链接，也不会上传笔记。示例全部是虚构数据。

在项目根目录执行上述命令即可。将 `--notes` 和 `--manifest` 改成你的笔记目录和清单路径。报告的笔记路径相对于扫描目录，退出码可用于本地脚本和 CI。这个工具只核对引用完整性，不验证材料真伪或结论。清单只供当前目录使用时，可加 `--report-unused` 查找未被引用的来源；如果有笔记无法读取，则不会误报未引用来源。

## Maintenance

Run the unit tests and included CLI example before merging changes. Add a synthetic regression fixture for each bug; never commit real research records or confidential links. For a release, add only completed changes to [CHANGELOG.md](CHANGELOG.md). A possible next improvement is structured inline-code handling.
