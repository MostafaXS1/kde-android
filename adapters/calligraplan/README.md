# Calligra Plan on Android

Qt6/KF6 Android port of Calligra Plan 4.0.1 (`com.anything.calligraplan`) built on
the shared `qt-common/` Calligra Plan core cache.

- Full desktop Calligra Plan Widgets/KXmlGui project planner: project/task/
  resource/account editors, WBS, schedules, Gantt views (KGantt6), charts
  (KChart6), reports generator, task modules, templates (Simple/Plain + shared
  resources), XMLGUI menus/toolbars/dockers.
- Core libs from the shared Calligra Plan 4.0.1 per-ABI cache:
  `calligraplanmain`, `calligraplanprivate`, `calligraplanui`,
  `calligraplankernel`, `calligraplanmodels`, `calligraplanodf`,
  `calligraplanstore`, `calligraplanplugin`, `calligraplanwidgets`,
  `calligraplanwidgetutils`, `calligraplankundo2`, `calligraplantjscheduler`,
  plus KDiagram 3.0.1 (`KChart6`, `KGantt6`).
- Bundled plugins: Plan part (`calligraplan/parts`), TaskJuggler scheduler
  (`calligraplan/schedulers`), and Plan/Planner/MS Project import filters
  (`calligraplan/formatfilters`).
- Bundled templates (`calligraplan/templates`), report templates, application
  and MIME icons, KXMLGUI `.rc` resources compiled into a Qt resource, Breeze
  Dark `.rcc`, Breeze 6 `QStyle`, `PlasmaPopupWM` in-window topbar/dialog
  manager, `PlasmaInsetsHelper`, Android Settings toolbar button (immersive
  toggle + hold-to-right-click + All Files Access), writable POSIX dialogs
  defaulting to `/storage/emulated/0` with Plan filters first and
  `All files (*)` last.
- `ACTION_VIEW`/`ACTION_EDIT` intents scoped to Plan's own types
  (`application/x-vnd.kde.plan`, `application/x-vnd.kde.kplato`,
  `application/x-planner`; extensions `.plan`, `.kplato`, `.planner`) with
  strict runtime extension/MIME guards and content:// URI import.
- Disabled cleanly on Android: KCrash, Qt6Keychain/QCA2/Wallet, KF6DocTools/
  translations, Work Package and Portfolio companion desktop executables,
  KParts linking (Plan's `KoPart` is a QObject), Python scripting, Qt6DBus/
  KF6DBusAddons, calendar export (KF6CalendarCore), holiday calendar (KF6Holidays),
  and MS Project/Planner import filters remain available as file-dialog import
  filters where their runtime dependencies exist (MPXJ MS Project import
  additionally requires an external Java runtime unavailable on-device; only
  Plan/KPlato/Planner file types are claimed in the manifest).
