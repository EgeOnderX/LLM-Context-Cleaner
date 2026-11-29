#!/usr/bin/env python3
"""
LLM Context & Comment Cleaner
A dependency-free desktop utility for preparing source files for LLM context.
Python 3.9+; uses only the Python standard library (Tkinter is included with most Python installs).
"""

from __future__ import annotations

import ast
import io
import os
import re
import tokenize
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


APP_NAME = "LLM Context & Comment Cleaner"
SUPPORTED_TEXT_EXTENSIONS = {
    ".py", ".pyw", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".java",
    ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".go", ".rs", ".swift",
    ".kt", ".kts", ".php", ".css", ".scss", ".less", ".sql", ".sh", ".bash",
    ".rb", ".lua", ".r", ".pl", ".m", ".mm", ".scala", ".dart", ".vue",
    ".html", ".htm", ".xml", ".jsonc", ".yaml", ".yml", ".toml", ".ini",
    ".cfg", ".txt"
}


@dataclass
class FileRecord:
    path: Path
    raw_text: str
    cleaned_text: str = ""
    included: bool = True
    raw_chars: int = 0
    cleaned_chars: int = 0
    removed_chars: int = 0
    removed_lines: int = 0
    encoding_note: str = ""


def mask_spans(text: str, spans: list[tuple[int, int]]) -> str:
    """Replace characters in spans with spaces while preserving every newline."""
    chars = list(text)
    for start, end in spans:
        start = max(0, start)
        end = min(len(chars), end)
        for i in range(start, end):
            if chars[i] not in "\r\n":
                chars[i] = " "
    return "".join(chars)


def offsets_for_lines(text: str) -> list[int]:
    offsets = [0]
    for match in re.finditer("\n", text):
        offsets.append(match.end())
    return offsets


def python_comment_spans(source: str) -> list[tuple[int, int]]:
    """Use Python's tokenizer, so # inside strings and f-strings is not treated as a comment."""
    spans = []
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                start_line, start_col = tok.start
                end_line, end_col = tok.end
                start = offsets[start_line - 1] + start_col
                end = offsets[end_line - 1] + end_col
                spans.append((start, end))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        # On incomplete/invalid Python, do not guess at comment boundaries.
        # The caller can still use docstring cleanup only if AST parsing succeeds.
        return []
    return spans


def python_docstring_spans(source: str) -> list[tuple[int, int]]:
    """Find module, class and function docstrings using the Python AST."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, TypeError):
        return []
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    spans = []

    def visit_body(node):
        body = getattr(node, "body", None)
        if not body:
            return
        first = body[0]
        if (isinstance(first, ast.Expr)
                and isinstance(first.value, (ast.Str, ast.Constant))
                and isinstance(getattr(first.value, "value", None), str)):
            start_line = first.lineno
            end_line = getattr(first, "end_lineno", first.lineno)
            start = offsets[start_line - 1]
            end = offsets[min(end_line, len(offsets) - 1)]
            spans.append((start, end))
        for child in body:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                visit_body(child)

    visit_body(tree)
    return spans


def generic_comment_spans(source: str) -> list[tuple[int, int]]:
    """
    Small lexer for C/JS-style comments. Quoted strings, escaped quotes and
    backtick template literals are protected. Template expressions are treated
    as part of the template literal to avoid deleting text accidentally.
    """
    spans = []
    i, n = 0, len(source)
    state = "normal"
    quote_start = 0
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if state == "normal":
            if ch in ("'", '"', "`"):
                state = {"'": "single", '"': "double", "`": "template"}[ch]
                quote_start = i
                i += 1
            elif ch == "/" and nxt == "/":
                start = i
                i += 2
                while i < n and source[i] not in "\r\n":
                    i += 1
                spans.append((start, i))
            elif ch == "/" and nxt == "*":
                start = i
                i += 2
                while i < n and not (source[i] == "*" and i + 1 < n and source[i + 1] == "/"):
                    i += 1
                i = min(n, i + 2)
                spans.append((start, i))
            else:
                i += 1
        elif state in ("single", "double", "template"):
            delimiter = {"single": "'", "double": '"', "template": "`"}[state]
            if ch == "\\":
                i += 2
            elif ch == delimiter:
                state = "normal"
                i += 1
            else:
                i += 1
    return spans


def collapse_blank_lines(source: str, max_blank_lines: int = 1) -> str:
    """Limit consecutive blank lines without touching indentation or code lines."""
    lines = source.splitlines(keepends=True)
    result = []
    blank_count = 0
    for line in lines:
        if line.strip() == "":
            blank_count += 1
            if blank_count <= max_blank_lines:
                result.append(line if line.endswith(("\n", "\r")) else line)
        else:
            blank_count = 0
            result.append(line)
    return "".join(result)


def count_removed_lines(before: str, after: str) -> int:
    return max(0, len(before.splitlines()) - len(after.splitlines()))


def clean_source(source: str, language: str, remove_docstrings: bool,
                 squeeze_blanks: bool) -> tuple[str, int, int]:
    spans = []
    if language == "python":
        spans.extend(python_comment_spans(source))
        intermediate = mask_spans(source, spans)
        if remove_docstrings:
            # AST coordinates refer to original source. Mask docstrings on the
            # original text too, then combine both span sets to avoid offset drift.
            spans.extend(python_docstring_spans(source))
            intermediate = mask_spans(source, spans)
    else:
        spans = generic_comment_spans(source)
        intermediate = mask_spans(source, spans)

    if squeeze_blanks:
        intermediate = collapse_blank_lines(intermediate, 1)

    removed_chars = max(0, len(source) - len(intermediate))
    removed_lines = count_removed_lines(source, intermediate)
    return intermediate, removed_chars, removed_lines


def detect_language(path: Path) -> str:
    return "python" if path.suffix.lower() in {".py", ".pyw"} else "generic"


def read_text_file(path: Path) -> tuple[str, str]:
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig"), "UTF-8"
    except UnicodeDecodeError:
        # Latin-1 maps every byte, avoiding a crash or silent data loss.
        return data.decode("latin-1"), "Latin-1 fallback (non-UTF-8 file)"


class CleanerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1180x780")
        self.root.minsize(900, 600)
        self.records: dict[str, FileRecord] = {}
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        toolbar = ttk.Frame(self.root, padding=8)
        toolbar.grid(row=0, column=0, sticky="ew")
        for col in range(8):
            toolbar.columnconfigure(col, weight=0)
        ttk.Button(toolbar, text="Add files", command=self.add_files).grid(row=0, column=0, padx=3)
        ttk.Button(toolbar, text="Add folder", command=self.add_folder).grid(row=0, column=1, padx=3)
        ttk.Button(toolbar, text="Remove selected", command=self.remove_selected).grid(row=0, column=2, padx=3)
        ttk.Button(toolbar, text="Export package", command=self.export_package).grid(row=0, column=3, padx=3)
        ttk.Button(toolbar, text="Copy package", command=self.copy_package).grid(row=0, column=4, padx=3)

        options = ttk.LabelFrame(toolbar, text="Cleaning options", padding=6)
        options.grid(row=0, column=5, padx=(12, 4), sticky="w")
        self.docstrings_var = tk.BooleanVar(value=False)
        self.blank_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(options, text="Remove Python docstrings", variable=self.docstrings_var,
                        command=self.refresh).grid(row=0, column=0, sticky="w")
        ttk.Checkbutton(options, text="Collapse blank lines", variable=self.blank_var,
                        command=self.refresh).grid(row=1, column=0, sticky="w")

        settings = ttk.LabelFrame(toolbar, text="Token estimate", padding=6)
        settings.grid(row=0, column=6, padx=4, sticky="w")
        self.ratio_var = tk.StringVar(value="4")
        self.budget_var = tk.StringVar(value="0")
        ttk.Label(settings, text="Characters / token").grid(row=0, column=0, sticky="w")
        ratio = ttk.Entry(settings, textvariable=self.ratio_var, width=7)
        ratio.grid(row=0, column=1, padx=4)
        ratio.bind("<KeyRelease>", lambda _e: self.refresh())
        ttk.Label(settings, text="Budget (0 = off)").grid(row=1, column=0, sticky="w")
        budget = ttk.Entry(settings, textvariable=self.budget_var, width=7)
        budget.grid(row=1, column=1, padx=4)
        budget.bind("<KeyRelease>", lambda _e: self.refresh())

        main = ttk.Panedwindow(self.root, orient=tk.VERTICAL)
        main.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))

        upper = ttk.Frame(main)
        upper.rowconfigure(0, weight=1)
        upper.columnconfigure(0, weight=1)
        columns = ("include", "file", "raw", "clean", "tokens", "share", "removed")
        self.tree = ttk.Treeview(upper, columns=columns, show="headings", selectmode="browse")
        headings = {
            "include": ("Include", 65), "file": ("File", 360), "raw": ("Raw chars", 90),
            "clean": ("Clean chars", 95), "tokens": ("Est. tokens", 95),
            "share": ("Project share", 105), "removed": ("Removed chars", 105)
        }
        for key, (label, width) in headings.items():
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, anchor="w" if key == "file" else "center")
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll = ttk.Scrollbar(upper, orient="vertical", command=self.tree.yview)
        yscroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=yscroll.set)
        self.tree.bind("<Button-1>", self.on_tree_click)
        self.tree.bind("<Double-1>", self.preview_selected)
        main.add(upper, weight=3)

        lower = ttk.Frame(main, padding=(0, 8, 0, 0))
        lower.columnconfigure(0, weight=1)
        lower.rowconfigure(1, weight=1)
        self.summary_var = tk.StringVar()
        ttk.Label(lower, textvariable=self.summary_var, font=("TkDefaultFont", 10, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 6))
        self.preview = tk.Text(lower, wrap="none", height=14, undo=False)
        self.preview.grid(row=1, column=0, sticky="nsew")
        preview_y = ttk.Scrollbar(lower, orient="vertical", command=self.preview.yview)
        preview_y.grid(row=1, column=1, sticky="ns")
        self.preview.configure(yscrollcommand=preview_y.set)
        main.add(lower, weight=2)

        self.status_var = tk.StringVar(value="Ready. Add source files or a folder to begin.")
        ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor="w",
                  padding=(8, 4)).grid(row=2, column=0, sticky="ew")

    def add_files(self):
        paths = filedialog.askopenfilenames(title="Choose source files")
        self._add_paths([Path(p) for p in paths])

    def add_folder(self):
        folder = filedialog.askdirectory(title="Choose a source folder")
        if not folder:
            return
        paths = []
        for path in Path(folder).rglob("*"):
            if path.is_file() and (path.suffix.lower() in SUPPORTED_TEXT_EXTENSIONS or not path.suffix):
                paths.append(path)
        self._add_paths(paths)

    def _add_paths(self, paths):
        added, errors = 0, []
        for path in paths:
            key = str(path.resolve())
            if key in self.records:
                continue
            try:
                text, encoding = read_text_file(path)
                self.records[key] = FileRecord(path=path, raw_text=text, raw_chars=len(text),
                                               encoding_note=encoding)
                added += 1
            except (OSError, PermissionError) as exc:
                errors.append(f"{path}: {exc}")
        self.refresh()
        self.status_var.set(f"Added {added} file(s)." + (f" {len(errors)} file(s) could not be read." if errors else ""))
        if errors:
            messagebox.showwarning("Some files could not be read", "\n".join(errors[:10]))

    def remove_selected(self):
        selection = self.tree.selection()
        if not selection:
            return
        key = selection[0]
        self.records.pop(key, None)
        self.refresh()

    def on_tree_click(self, event):
        item = self.tree.identify_row(event.y)
        column = self.tree.identify_column(event.x)
        if item and column == "#1":
            record = self.records.get(item)
            if record:
                record.included = not record.included
                self.refresh()

    def preview_selected(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            return
        record = self.records.get(selection[0])
        if record:
            self.preview.delete("1.0", tk.END)
            self.preview.insert("1.0", record.cleaned_text)

    def _token_ratio(self):
        try:
            value = float(self.ratio_var.get().strip())
            return value if value > 0 else 4.0
        except (ValueError, AttributeError):
            return 4.0

    def _budget(self):
        try:
            return max(0, int(self.budget_var.get().strip()))
        except (ValueError, AttributeError):
            return 0

    def refresh(self):
        ratio = self._token_ratio()
        for record in self.records.values():
            language = detect_language(record.path)
            cleaned, removed, removed_lines = clean_source(
                record.raw_text, language, self.docstrings_var.get(), self.blank_var.get())
            record.cleaned_text = cleaned
            record.cleaned_chars = len(cleaned)
            record.removed_chars = removed
            record.removed_lines = removed_lines

        for item in self.tree.get_children():
            self.tree.delete(item)

        included = [r for r in self.records.values() if r.included]
        token_map = {str(r.path.resolve()): int(round(r.cleaned_chars / ratio)) for r in included}
        total_tokens = sum(token_map.values())
        ordered = sorted(self.records.items(), key=lambda pair: token_map.get(pair[0], 0), reverse=True)
        for key, record in ordered:
            tokens = token_map.get(key, 0)
            share = (tokens / total_tokens * 100) if total_tokens else 0
            marker = "✓" if record.included else "—"
            self.tree.insert("", "end", iid=key, values=(
                marker, str(record.path), record.raw_chars, record.cleaned_chars,
                tokens if record.included else "—",
                f"{share:.1f}%" if record.included else "—",
                record.removed_chars
            ))

        raw_total = sum(r.raw_chars for r in included)
        clean_total = sum(r.cleaned_chars for r in included)
        removed_total = sum(r.removed_chars for r in included)
        budget = self._budget()
        budget_text = ""
        if budget:
            fill = total_tokens / budget * 100
            budget_text = f" | Budget: {fill:.1f}% ({'OVER LIMIT' if total_tokens > budget else 'within limit'})"
        self.summary_var.set(
            f"Included: {len(included)}/{len(self.records)} files  |  "
            f"Estimated tokens: {total_tokens:,}  |  Raw: {raw_total:,} chars  |  "
            f"Clean: {clean_total:,} chars  |  Removed: {removed_total:,} chars{budget_text}"
        )
        self.status_var.set(
            "Click the Include column to toggle a file. Double-click a file to preview its cleaned content. "
            "Shares are recalculated across included files."
        )
        self._render_package_preview()

    def build_package(self):
        parts = []
        for record in sorted((r for r in self.records.values() if r.included),
                             key=lambda r: str(r.path).lower()):
            parts.append(f"===== FILE: {record.path} =====\n{record.cleaned_text.rstrip()}\n")
        return "\n".join(parts).rstrip() + ("\n" if parts else "")

    def _render_package_preview(self):
        self.preview.delete("1.0", tk.END)
        self.preview.insert("1.0", self.build_package())

    def copy_package(self):
        package = self.build_package()
        self.root.clipboard_clear()
        self.root.clipboard_append(package)
        self.root.update()
        self.status_var.set(f"Copied package ({len(package):,} characters) to clipboard.")

    def export_package(self):
        package = self.build_package()
        if not package:
            messagebox.showinfo("Nothing to export", "Add and include at least one file.")
            return
        target = filedialog.asksaveasfilename(
            title="Export cleaned context package",
            defaultextension=".txt",
            filetypes=[("Text package", "*.txt"), ("Markdown", "*.md"), ("All files", "*.*")]
        )
        if not target:
            return
        try:
            Path(target).write_text(package, encoding="utf-8", newline="\n")
            self.status_var.set(f"Exported package to {target}")
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc))


def main():
    root = tk.Tk()
    CleanerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
