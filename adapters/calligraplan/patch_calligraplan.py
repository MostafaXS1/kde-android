#!/usr/bin/env python3
"""Idempotent app-specific Android wrapper patches for Calligra Plan."""
from __future__ import annotations

import sys
from pathlib import Path

REPLACEMENTS = {
    "@@APP_COMPONENT@@": "calligraplan",
    "@@APP_TITLE@@": "Calligra Plan",
    "@@APP_DESCRIPTION@@": "Project Planning and Management Tool",
    "@@APP_DESKTOP@@": "org.kde.calligraplan",
    "@@APP_MIME@@": "application/x-vnd.kde.plan",
    "@@APP_BRIDGE_NS@@": "calligraplan_android",
    "@@APP_BRIDGE_HEADER@@": "calligraplan_android_bridge.h",
    "@@APP_VERSION@@": "4.0.1",
}


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: patch_calligraplan.py <staged-calligraplan-source>")
    root = Path(sys.argv[1]).resolve()
    main_cpp = root / "src" / "main.cpp"
    cmake = root / "CMakeLists.txt"
    if not main_cpp.is_file() or not cmake.is_file():
        raise SystemExit(f"ERROR: missing staged wrapper files under {root}")
    text = main_cpp.read_text(encoding="utf-8")
    if "/* CALLIGRAPLAN_ANDROID_APP_PATCHED */" not in text:
        for key, value in REPLACEMENTS.items():
            text = text.replace(key, value)
        remaining = [k for k in REPLACEMENTS if k in text]
        if remaining:
            raise SystemExit(f"ERROR: unresolved placeholders in main.cpp: {remaining}")
        text = text.replace(
            "// CALLIGRAPLAN_ANDROID_MAIN_TEMPLATE",
            "// CALLIGRAPLAN_ANDROID_MAIN_TEMPLATE\n/* CALLIGRAPLAN_ANDROID_APP_PATCHED */\n"
            'static constexpr const char *kCalligraPlanAndroidApp = "calligraplan";',
            1,
        )
        main_cpp.write_text(text, encoding="utf-8")
        print("[patch_calligraplan] patched main.cpp for Calligra Plan")
    cm = cmake.read_text(encoding="utf-8")
    if "# CALLIGRAPLAN_ANDROID_WRAPPER_PATCHED" not in cm:
        cm += "\n# CALLIGRAPLAN_ANDROID_WRAPPER_PATCHED\ntarget_compile_definitions(calligraplan PRIVATE CALLIGRAPLAN_ANDROID_APP=\"calligraplan\")\n"
        cmake.write_text(cm, encoding="utf-8")
        print("[patch_calligraplan] patched CMakeLists.txt for Calligra Plan")


if __name__ == "__main__":
    main()
