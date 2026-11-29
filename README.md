# LLM Context & Comment Cleaner

A lightweight, offline desktop tool that cleans source-code comments before you send code to an LLM. It uses only the Python standard library and does not upload, transmit, or send source files anywhere.

## Features

- **String-safe comment removal:** Python comments are identified with Python's `tokenize` module. C/Java/JavaScript-style comments (`//` and `/* ... */`) are detected with a quote- and escape-aware state machine.
- **Optional Python docstring removal:** Uses the Python AST to identify module, class, and function docstrings.
- **Blank-line compaction:** Optionally limits consecutive blank lines.
- **Per-file context accounting:** Shows raw and cleaned character counts, estimated tokens, removed characters, and each included file's percentage of the included project token total.
- **Live inclusion simulation:** Toggle files on or off to recalculate totals and percentages immediately.
- **Context budget indicator:** Enter a token budget (for example, `8000` or `32000`) to see estimated usage and whether the budget is exceeded.
- **One-package export:** Combines included files into a single text package with file-path headers. Copy it to the clipboard or export it as TXT/Markdown.
- **No external dependencies:** Python standard library only.

---


<img width="1187" height="785" alt="image" src="https://github.com/user-attachments/assets/cbb02c4f-6c13-4d86-be79-1f233d49db0d" />


## Requirements

- Python 3.9 or newer.
- Tkinter. It is bundled with standard Python distributions on many systems. On some Linux distributions it is installed separately (for example, the `python3-tk` package).

## Run

```bash
python3 llm_context_cleaner.py
```

On Windows:

```powershell
py llm_context_cleaner.py
```

## Usage

1. Click **Add files** or **Add folder**.
2. Choose whether to remove Python docstrings and whether to compact blank lines.
3. Set **Characters / token**. The default is `4`, a rough estimate, not a tokenizer-specific count.
4. Optionally enter a context budget such as `8000` or `32000`. Set it to `0` to disable the budget indicator.
5. Click the **Include** column to toggle files. The token total and each file's project share update immediately.
6. Double-click a file to inspect its cleaned content. The lower preview displays the combined package.
7. Click **Copy package** or **Export package**.

## Cleaning behavior and limitations

- The cleaner preserves quoted strings, escaped quotes, and backtick template literals when scanning C/Java/JavaScript-style syntax. Template literals are treated as a whole string; comments inside `${...}` expressions are therefore preserved rather than parsed.
- Python comments are handled by `tokenize`, so `#` inside ordinary strings and f-strings is not mistaken for a comment. If Python tokenization fails on malformed/incomplete source, comment removal is skipped for that file rather than risking destructive edits.
- Python docstrings are removed only when the source parses successfully with `ast`. The tool masks their characters while preserving newline positions.
- The generic scanner targets `//` and `/* ... */`. It does not attempt to parse every language-specific construct (for example, HTML comments, Rust raw strings, or nested block comments). Review the preview before using the output.
- The fallback decoder is Latin-1. This avoids a crash on non-UTF-8 input, but unusual legacy encodings may still display incorrectly.
- Token counts are estimates based on characters per token. Actual tokenization varies by model, language, whitespace, and tokenizer. For precise counts, use the target model's tokenizer separately.
- This tool is a local preprocessing utility. It does not connect to Claude, Ollama, or any other LLM.

## Privacy

All processing happens locally on your machine. The application contains no networking code and does not make LLM API calls.

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).

---

Copyright 2026 Ege Önder
