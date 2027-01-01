# Kate for Android (`com.anything.kate`)

[KDE Kate](https://kate-editor.org/) 27.03.70 built on the shared `qt-common/` Qt6/KF6 Android infrastructure for `arm64-v8a` and `x86_64` (separate per-ABI APKs, never universal).

## Features

- **KTextEditor 6.33.0** compiled from source per ABI: full KSyntaxHighlighting syntax definitions & themes, code folding, minimap, multi-cursor editing, Vi input mode, regex search/replace, scripting/indentation.
- **Kate & Plugins**: file tree, project manager + Git panel, search, LSP client, tab switcher, text filter, snippets, symbol viewer, format, Git blame/decorations, bookmarks, build plugin, external tools, file browser, session/welcome view, and more.
- **Native KDE Breeze 6 `QStyle`** + Breeze Dark icon theme (`.rcc`) + `PlasmaPopupWM` Breeze/KWin 6 dialog chrome.
- **Android Integration** (`KateActivity`): sticky immersive mode, `OnBackInvokedCallback` → JNI `nativeHandleBack`, writable POSIX file dialogs (`Qt::AA_DontUseNativeDialogs`), `ACTION_VIEW`/`ACTION_EDIT` for text/code files (resolving `content://` URIs), and Android Settings dialog (immersive toggle + hold-to-right-click `135–4000 ms`).

## Termux & PRoot Linux Backend Setup

Accessible during first-run setup and anytime from the **Linux Setup** toolbar button (or Settings menu):

- **Termux (`com.termux`)**: detects installed Termux, offers one-tap install of pinned `v0.118.3` (`PINNED_ARM64` / `PINNED_UNIVERSAL` SHA-256 verified via `PackageInstaller`), requests `com.termux.permission.RUN_COMMAND`, shows the copyable one-line setup command (`termux-setup-storage; ... allow-external-apps=true ...; termux-reload-settings`), verifies shared storage access, and forwards commands / `git` / LSP servers / build tools via `TermuxBroker` + bundled `libkate_termux_exec.so` shim.
- **PRoot Container (built-in, no Termux required)**: installs a SHA-256 verified rootfs inside Kate's private storage (`debian`, `ubuntu`, `alpine`, `fedora`, or `arch`) for both `arm64-v8a` and `x86_64` using bundled Termux PRoot runtime binaries, then runs `git`, formatters, build tools, and LSP servers directly through `QProcess`.

## Build

```bash
./build.sh kate --abi arm64-v8a
./build.sh kate --abi x86_64
```
