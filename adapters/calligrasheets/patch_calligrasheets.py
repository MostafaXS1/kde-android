#!/usr/bin/env python3
"""Idempotent app-specific Android wrapper patches for Calligra Sheets."""
from __future__ import annotations

import sys
from pathlib import Path

REPLACEMENTS = {
    "@@APP_COMPONENT@@": "calligrasheets",
    "@@APP_TITLE@@": "Calligra Sheets",
    "@@APP_DESCRIPTION@@": "Spreadsheet Application",
    "@@APP_DESKTOP@@": "org.kde.calligra.sheets",
    "@@APP_MIME@@": "application/vnd.oasis.opendocument.spreadsheet",
    "@@APP_BRIDGE_NS@@": "calligrasheets_android",
    "@@APP_BRIDGE_HEADER@@": "calligrasheets_android_bridge.h",
}


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: patch_calligrasheets.py <staged-calligra-source>")
    root = Path(sys.argv[1]).resolve()
    main_cpp = root / "src" / "main.cpp"
    cmake = root / "CMakeLists.txt"
    if not main_cpp.is_file() or not cmake.is_file():
        raise SystemExit(f"ERROR: missing staged wrapper files under {root}")
    text = main_cpp.read_text(encoding="utf-8")
    if "/* CALLIGRA_ANDROID_APP_PATCHED */" not in text:
        for key, value in REPLACEMENTS.items():
            text = text.replace(key, value)
        remaining = [k for k in REPLACEMENTS if k in text]
        if remaining:
            raise SystemExit(f"ERROR: unresolved placeholders in main.cpp: {remaining}")
        text = text.replace(
            "// CALLIGRA_ANDROID_MAIN_TEMPLATE",
            "// CALLIGRA_ANDROID_MAIN_TEMPLATE\n/* CALLIGRA_ANDROID_APP_PATCHED */\n"
            'static constexpr const char *kCalligraAndroidApp = "calligrasheets";',
            1,
        )
        main_cpp.write_text(text, encoding="utf-8")
        print(f"[patch_calligrasheets] patched main.cpp for Calligra Sheets")
    cm = cmake.read_text(encoding="utf-8")
    if "# CALLIGRA_ANDROID_WRAPPER_PATCHED" not in cm:
        cm += "\n# CALLIGRA_ANDROID_WRAPPER_PATCHED\ntarget_compile_definitions(calligrasheets PRIVATE CALLIGRA_ANDROID_APP=\"calligrasheets\")"
        cmake.write_text(cm, encoding="utf-8")
        print(f"[patch_calligrasheets] patched CMakeLists.txt for Calligra Sheets")


if __name__ == "__main__":
    main()
