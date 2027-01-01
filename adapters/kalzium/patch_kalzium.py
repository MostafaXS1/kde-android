#!/usr/bin/env python3
"""Idempotent Android patches for KDE Kalzium."""
from __future__ import annotations

import sys
from pathlib import Path


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ERROR: anchor not unique/found ({count}): {label}")
    return text.replace(old, new, 1)


def patch_root_cmake(root: Path) -> None:
    path = root / "CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KALZIUM_ANDROID_ROOT_CMAKE" in text:
        print("kalzium CMakeLists.txt: already patched")
        return

    old_optional = """find_package(Gettext REQUIRED)
find_package(PkgConfig)
find_package(OpenBabel3 3.1)
if(NOT ${OpenBabel3_FOUND})
    find_package(OpenBabel2)
endif()
find_package(AvogadroLibs)
find_package(Eigen3 CONFIG)
find_package(OCaml)
find_package(Libfacile)

pkg_check_modules(CHEMICAL_MIME_DATA chemical-mime-data)
check_include_files(ieeefp.h HAVE_IEEEFP_H)"""
    new_optional = """# KALZIUM_ANDROID_ROOT_CMAKE
find_package(Gettext REQUIRED)
find_package(PkgConfig)
if(ANDROID)
    message(STATUS "Kalzium on Android: desktop OpenBabel/Avogadro/Eigen/OCaml/Facile backends disabled")
    set(OpenBabel3_FOUND FALSE)
    set(OPENBABEL2_FOUND FALSE)
    set(AvogadroLibs_FOUND FALSE)
    set(Eigen3_FOUND FALSE)
    set(OCAML_FOUND FALSE)
    set(LIBFACILE_FOUND FALSE)
else()
    find_package(OpenBabel3 3.1)
    if(NOT ${OpenBabel3_FOUND})
        find_package(OpenBabel2)
    endif()
    find_package(AvogadroLibs)
    find_package(Eigen3 CONFIG)
    find_package(OCaml)
    find_package(Libfacile)

    pkg_check_modules(CHEMICAL_MIME_DATA chemical-mime-data)
endif()
check_include_files(ieeefp.h HAVE_IEEEFP_H)"""
    text = replace_once(text, old_optional, new_optional, "root CMake optional chemistry deps")

    old_qt = """find_package(Qt6 ${QT_MIN_VERSION} REQUIRED COMPONENTS
    Core
    Gui
    Svg
    Widgets
    Xml
    Core5Compat
    StateMachine
    Qml
    OpenGLWidgets
)"""
    new_qt = """find_package(Qt6 ${QT_MIN_VERSION} REQUIRED COMPONENTS
    Core
    Gui
    Svg
    Widgets
    Xml
    Core5Compat
    Qml
)
if(NOT ANDROID)
    find_package(Qt6 ${QT_MIN_VERSION} REQUIRED COMPONENTS
        OpenGLWidgets
    )
endif()"""
    text = replace_once(text, old_qt, new_qt, "root CMake Qt6 components")

    old_kf6 = """find_package(KF6 ${KF_MIN_VERSION} REQUIRED COMPONENTS
    Config
    ConfigWidgets
    CoreAddons
    DocTools
    I18n
    ItemViews
    KIO
    Plotting
    UnitConversion
    WidgetsAddons
    TextWidgets
    XmlGui
    Crash
)"""
    new_kf6 = """find_package(KF6 ${KF_MIN_VERSION} REQUIRED COMPONENTS
    Config
    ConfigWidgets
    CoreAddons
    I18n
    ItemViews
    KIO
    Plotting
    UnitConversion
    WidgetsAddons
    TextWidgets
    XmlGui
)

if(NOT ANDROID)
    find_package(KF6DocTools ${KF_MIN_VERSION})
    find_package(KF6Crash ${KF_MIN_VERSION})
endif()"""
    text = replace_once(text, old_kf6, new_kf6, "root CMake KF6 components")
    path.write_text(text, encoding="utf-8")
    print("kalzium CMakeLists.txt: patched for Android")


def patch_src_cmake(root: Path) -> None:
    path = root / "src/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KALZIUM_ANDROID_SRC_CMAKE" in text:
        print("kalzium src/CMakeLists.txt: already patched")
        return

    text = replace_once(
        text,
        "add_executable(kalzium)\n",
        """# KALZIUM_ANDROID_SRC_CMAKE
if(ANDROID)
    qt_add_executable(kalzium main.cpp)
    set_target_properties(kalzium PROPERTIES
        PREFIX "lib"
        OUTPUT_NAME "kalzium"
        QT_ANDROID_PACKAGE_SOURCE_DIR "${CMAKE_SOURCE_DIR}/android-kalzium"
        QT_ANDROID_MIN_SDK_VERSION 28
        QT_ANDROID_TARGET_SDK_VERSION 36
    )
else()
    add_executable(kalzium main.cpp)
endif()
""",
        "src CMake executable",
    )
    text = replace_once(text, "   main.cpp\n", "", "src CMake main.cpp duplicate")
    text = replace_once(
        text,
        "   psetable/statemachine.cpp\n   psetable/statemachine.h\n",
        "",
        "src CMake state machine sources",
    )
    text = replace_once(
        text,
        "   kalzium.qrc\n)\n",
        """   kalzium.qrc
)

if(ANDROID)
   target_sources(kalzium PRIVATE android/kalzium_android_bridge.cpp)
endif()
""",
        "src CMake android bridge",
    )

    old_links = """target_link_libraries(kalzium
    KF6::ConfigWidgets
    KF6::ItemViews
    KF6::KIOWidgets
    KF6::Plotting
    KF6::TextWidgets
    KF6::UnitConversion
    KF6::XmlGui
    KF6::Crash
    Qt::Svg
    Qt::Qml
    Qt::StateMachine
    science
)"""
    new_links = """target_link_libraries(kalzium PRIVATE
    KF6::ConfigWidgets
    KF6::ItemViews
    KF6::KIOWidgets
    KF6::Plotting
    KF6::TextWidgets
    KF6::UnitConversion
    KF6::XmlGui
    Qt::Svg
    Qt::Qml
    science
)

if(TARGET KF6::Crash)
    target_link_libraries(kalzium PRIVATE KF6::Crash)
endif()"""
    text = replace_once(text, old_links, new_links, "src CMake kalzium link")

    for old, new, label in [
        (
            "target_link_libraries(kalzium ${OPENBABEL_LIBRARIES})",
            "target_link_libraries(kalzium PRIVATE ${OPENBABEL_LIBRARIES})",
            "kalzium OpenBabel link",
        ),
        (
            "target_link_libraries(kalzium\n         KF6::NewStuffWidgets",
            "target_link_libraries(kalzium PRIVATE\n         KF6::NewStuffWidgets",
            "kalzium molecule link",
        ),
        (
            "target_link_libraries(kalzium ${OCAML_ASMRUN_LIBRARY})",
            "target_link_libraries(kalzium PRIVATE ${OCAML_ASMRUN_LIBRARY})",
            "kalzium OCaml asmrun link",
        ),
        (
            "target_link_libraries(kalzium ${OCAML_STR_LIBRARY})",
            "target_link_libraries(kalzium PRIVATE ${OCAML_STR_LIBRARY})",
            "kalzium OCaml str link",
        ),
        (
            "target_link_libraries(kalzium ${OCAML_NUMS_LIBRARY})",
            "target_link_libraries(kalzium PRIVATE ${OCAML_NUMS_LIBRARY})",
            "kalzium OCaml nums link",
        ),
        (
            "target_link_libraries(kalzium m ${CMAKE_DL_LIBS})",
            "target_link_libraries(kalzium PRIVATE m ${CMAKE_DL_LIBS})",
            "kalzium dl link",
        ),
        (
            """file(GLOB ICONS_SRCS "${CMAKE_CURRENT_SOURCE_DIR}/*-apps-kalzium.png")
ecm_add_app_icon(kalzium ICONS ${ICONS_SRCS})""",
            """if(NOT ANDROID)
    file(GLOB ICONS_SRCS "${CMAKE_CURRENT_SOURCE_DIR}/*-apps-kalzium.png")
    ecm_add_app_icon(kalzium ICONS ${ICONS_SRCS})
endif()""",
            "kalzium app icon CMake",
        ),
        (
            """install(TARGETS kalzium ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})

install(PROGRAMS org.kde.kalzium.desktop org.kde.kalzium_cml.desktop DESTINATION ${KDE_INSTALL_APPDIR})
install(FILES settings/kalzium.kcfg DESTINATION ${KDE_INSTALL_KCFGDIR})""",
            """if(NOT ANDROID)
    install(TARGETS kalzium ${KDE_INSTALL_TARGETS_DEFAULT_ARGS})
    install(PROGRAMS org.kde.kalzium.desktop org.kde.kalzium_cml.desktop DESTINATION ${KDE_INSTALL_APPDIR})
endif()
install(FILES settings/kalzium.kcfg DESTINATION ${KDE_INSTALL_KCFGDIR})""",
            "kalzium install CMake",
        ),
    ]:
        text = replace_once(text, old, new, label)

    path.write_text(text, encoding="utf-8")
    print("kalzium src/CMakeLists.txt: patched for Android")

    compound = root / "compoundviewer/CMakeLists.txt"
    if compound.is_file():
        ctext = compound.read_text(encoding="utf-8")
        if "target_link_libraries(compoundviewer\n" in ctext:
            ctext = ctext.replace("target_link_libraries(compoundviewer\n", "target_link_libraries(compoundviewer PRIVATE\n", 1)
            compound.write_text(ctext, encoding="utf-8")
            print("kalzium compoundviewer/CMakeLists.txt: keyword link patched")


def patch_libscience_cmake(root: Path) -> None:
    path = root / "libscience/CMakeLists.txt"
    text = path.read_text(encoding="utf-8")
    if "KALZIUM_ANDROID_LIBSCIENCE_CMAKE" in text:
        print("kalzium libscience/CMakeLists.txt: already patched")
        return

    text = replace_once(
        text,
        "add_subdirectory(data)\nadd_subdirectory(tests)\n",
        """# KALZIUM_ANDROID_LIBSCIENCE_CMAKE
add_subdirectory(data)
if(NOT ANDROID)
    add_subdirectory(tests)
endif()
""",
        "libscience tests",
    )
    text = replace_once(
        text,
        """set_target_properties(science PROPERTIES
   VERSION ${KALZIUMLIB_VERSION}
   SOVERSION ${KALZIUMLIB_SOVERSION}
)""",
        """if(NOT ANDROID)
   set_target_properties(science PROPERTIES
      VERSION ${KALZIUMLIB_VERSION}
      SOVERSION ${KALZIUMLIB_SOVERSION}
   )
endif()""",
        "libscience version properties",
    )
    path.write_text(text, encoding="utf-8")
    print("kalzium libscience/CMakeLists.txt: patched for Android")


def patch_main_cpp(root: Path) -> None:
    path = root / "src/main.cpp"
    text = path.read_text(encoding="utf-8")
    if "KALZIUM_ANDROID_MAIN_CPP" in text:
        print("kalzium src/main.cpp: already patched")
        return

    text = replace_once(
        text,
        """#include <KAboutData>
#include <KCrash>
#include <KLocalizedString>

#include "kalzium.h"
#include "kalzium_version.h\"""",
        """// KALZIUM_ANDROID_MAIN_CPP
#include <KAboutData>
#ifndef Q_OS_ANDROID
#include <KCrash>
#endif
#include <KLocalizedString>

#include "kalzium.h"
#include "kalzium_version.h"

#ifdef Q_OS_ANDROID
#include "android/kalzium_android_bridge.h"
#endif""",
        "main.cpp includes",
    )

    text = replace_once(
        text,
        "int main(int argc, char **argv)\n",
        """#ifdef Q_OS_ANDROID
Q_DECL_EXPORT
#endif
int main(int argc, char **argv)
""",
        "main.cpp main export",
    )

    text = replace_once(
        text,
        """    QApplication::setWindowIcon(QIcon::fromTheme(QStringLiteral("kalzium")));

    KAboutData::setApplicationData(about);

    KCrash::initialize();""",
        """    QApplication::setWindowIcon(QIcon::fromTheme(QStringLiteral("kalzium")));

    KAboutData::setApplicationData(about);

#ifdef Q_OS_ANDROID
    kalzium_android::setupApplication(app);
#endif

#ifndef Q_OS_ANDROID
    KCrash::initialize();
#endif""",
        "main.cpp setupApplication/KCrash",
    )

    text = replace_once(
        text,
        """    QCommandLineParser parser;

#if defined(HAVE_OPENBABEL) && defined(HAVE_EIGEN) && defined(HAVE_AVOGADRO)
    parser.addOption(
        QCommandLineOption(QStringList() << QStringLiteral("m") << QStringLiteral("molecule"), i18n("Open the given molecule file"), QStringLiteral("file")));
#endif
    about.setupCommandLine(&parser);
    parser.process(app);
    about.processCommandLine(&parser);""",
        """#ifndef Q_OS_ANDROID
    QCommandLineParser parser;

#if defined(HAVE_OPENBABEL) && defined(HAVE_EIGEN) && defined(HAVE_AVOGADRO)
    parser.addOption(
        QCommandLineOption(QStringList() << QStringLiteral("m") << QStringLiteral("molecule"), i18n("Open the given molecule file"), QStringLiteral("file")));
#endif
    about.setupCommandLine(&parser);
    parser.process(app);
    about.processCommandLine(&parser);
#endif""",
        "main.cpp command line parser",
    )

    text = replace_once(
        text,
        """    Kalzium *mainWin = nullptr;

    if (app.isSessionRestored()) {
        kRestoreMainWindows<Kalzium>();
    } else {
        // no session.. just start up normally

        /// @todo do something with the command line args here

        mainWin = new Kalzium();
        mainWin->show();
#if defined(HAVE_OPENBABEL) && defined(HAVE_EIGEN) && defined(HAVE_AVOGADRO)
        const QStringList molecules = parser.values(QStringLiteral("molecule"));
        if (molecules.count() == 1) {
            mainWin->loadMolecule(molecules[0]);
        } else if (molecules.count() > 1) {
            QTextStream ts(stderr);
            ts << i18n("Can't open more than one molecule at a time");
        }
#endif
    }""",
        """    Kalzium *mainWin = nullptr;

#ifdef Q_OS_ANDROID
    mainWin = new Kalzium();
    mainWin->show();
    kalzium_android::attachToolbarButton(mainWin);
#else
    if (app.isSessionRestored()) {
        kRestoreMainWindows<Kalzium>();
    } else {
        // no session.. just start up normally

        /// @todo do something with the command line args here

        mainWin = new Kalzium();
        mainWin->show();
#if defined(HAVE_OPENBABEL) && defined(HAVE_EIGEN) && defined(HAVE_AVOGADRO)
        const QStringList molecules = parser.values(QStringLiteral("molecule"));
        if (molecules.count() == 1) {
            mainWin->loadMolecule(molecules[0]);
        } else if (molecules.count() > 1) {
            QTextStream ts(stderr);
            ts << i18n("Can't open more than one molecule at a time");
        }
#endif
    }
#endif""",
        "main.cpp main window setup",
    )

    path.write_text(text, encoding="utf-8")
    print("kalzium src/main.cpp: patched for Android")


def patch_kalzium_cpp(root: Path) -> None:
    path = root / "src/kalzium.cpp"
    text = path.read_text(encoding="utf-8")
    if "KALZIUM_ANDROID_KALZIUM_CPP" not in text:
        text = replace_once(
            text,
            '#include "kalzium.h"\n',
            '#include "kalzium.h"\n// KALZIUM_ANDROID_KALZIUM_CPP\n',
            "kalzium.cpp marker",
        )
        text = replace_once(
            text,
            """#ifndef HAVE_OPENBABEL
    m_pOBConverterAction->setEnabled(false);
#endif""",
            """#ifndef HAVE_OPENBABEL
    m_pOBConverterAction->setEnabled(false);
#ifdef Q_OS_ANDROID
    m_pOBConverterAction->setVisible(false);
#endif
#endif""",
            "kalzium.cpp hide OpenBabel action",
        )
        text = replace_once(
            text,
            """#if !defined(HAVE_OPENBABEL) || !defined(HAVE_EIGEN) || !defined(HAVE_AVOGADRO)
    m_pMoleculesviewer->setEnabled(false);
#endif""",
            """#if !defined(HAVE_OPENBABEL) || !defined(HAVE_EIGEN) || !defined(HAVE_AVOGADRO)
    m_pMoleculesviewer->setEnabled(false);
#ifdef Q_OS_ANDROID
    m_pMoleculesviewer->setVisible(false);
#endif
#endif""",
            "kalzium.cpp hide molecule editor action",
        )
        path.write_text(text, encoding="utf-8")
        print("kalzium src/kalzium.cpp: patched disabled desktop actions")
    else:
        print("kalzium src/kalzium.cpp: already patched")


def patch_data_paths(root: Path) -> None:
    changed = 0
    for pattern in ("*.cpp", "*.h"):
        for path in list((root / "src").rglob(pattern)) + list((root / "libscience").rglob(pattern)):
            text = path.read_text(encoding="utf-8")
            new_text = text.replace("QStandardPaths::AppLocalDataLocation", "QStandardPaths::AppDataLocation")
            new_text = new_text.replace("QStandardPaths::GenericDataLocation", "QStandardPaths::AppDataLocation")
            if new_text != text:
                path.write_text(new_text, encoding="utf-8")
                changed += 1
    print(f"kalzium data paths: AppDataLocation patched in {changed} file(s)")


PERIODIC_STATES_H = r"""/*
    SPDX-FileCopyrightText: 2011 Rebetez Etienne <etienne.rebetez@oberwallis.ch>

    SPDX-License-Identifier: GPL-2.0-or-later
*/

#ifndef PERIODICTABLESTATES_H
#define PERIODICTABLESTATES_H

// KALZIUM_ANDROID_STATE_MACHINE: dependency-free implementation (no Qt6 SCXML/QStateMachine)
#include <QGraphicsObject>
#include <QList>
#include <QPoint>
#include <QPointF>
#include <QRectF>

#include "elementitem.h"
#include "numerationitem.h"

class QParallelAnimationGroup;

class PeriodicTableStates
{
public:
    PeriodicTableStates(const QList<ElementItem *> &elementItemList, const QList<NumerationItem *> &numerationItemList);
    virtual ~PeriodicTableStates();

    QRectF pseRect(int tableIndex) const;
    void setTableState(int tableIndex);

private:
    void setNumerationItemPositions(int tableIndex, bool animate);
    int maxNumerationItemXCoordinate(int tableIndex);
    void placeItem(QGraphicsObject *object, const QPointF &target, bool animate, int factor = 1);
    void setElementItemPositions(int tableIndex, bool animate);

    QPoint hiddenPoint() const;

    QParallelAnimationGroup *m_group = nullptr;
    QList<ElementItem *> m_elementItemList;
    QList<NumerationItem *> m_numerationItemList;
    int m_width;
    int m_height;
    int m_currentTable = -1;
};

#endif // PERIODICTABLESTATES_H
"""

PERIODIC_STATES_CPP = r"""/*
    SPDX-FileCopyrightText: 2011 Rebetez Etienne <etienne.rebetez@oberwallis.ch>

    SPDX-License-Identifier: GPL-2.0-or-later
*/

// KALZIUM_ANDROID_STATE_MACHINE: direct animated layout switcher replacing QStateMachine.
#include "periodictablestates.h"

#include "psetables.h"

#include <prefs.h>

#include <QEasingCurve>
#include <QGraphicsObject>
#include <QHash>
#include <QParallelAnimationGroup>
#include <QPropertyAnimation>

PeriodicTableStates::PeriodicTableStates(const QList<ElementItem *> &elementItemList, const QList<NumerationItem *> &numerationItemList)
    : m_elementItemList(elementItemList)
    , m_numerationItemList(numerationItemList)
    , m_width(42)
    , m_height(42) // Some space between the elements (px40) looks nice.
{
    const int tableCount = pseTables::instance()->tables().count();
    if (tableCount <= 0) {
        return;
    }
    int initialTable = Prefs::table();
    if (initialTable < 0 || initialTable >= tableCount) {
        initialTable = 0;
    }
    m_currentTable = initialTable;
    setNumerationItemPositions(initialTable, false);
    setElementItemPositions(initialTable, false);
}

void PeriodicTableStates::placeItem(QGraphicsObject *object, const QPointF &target, bool animate, int factor)
{
    if (!object) {
        return;
    }
    if (!animate || !m_group) {
        object->setPos(target);
        return;
    }
    auto *anim = new QPropertyAnimation(object, "pos", m_group);
    anim->setDuration(1600 + factor * 2);
    anim->setEasingCurve(QEasingCurve::InOutExpo);
    anim->setStartValue(object->pos());
    anim->setEndValue(target);
    m_group->addAnimation(anim);
}

void PeriodicTableStates::setNumerationItemPositions(int tableIndex, bool animate)
{
    if (tableIndex < 0 || tableIndex >= pseTables::instance()->tables().count()) {
        return;
    }
    QHash<int, QPointF> targets;
    for (int i = 0; i < m_numerationItemList.size(); ++i) {
        targets.insert(i, QPointF(hiddenPoint()));
    }
    const int maxX = maxNumerationItemXCoordinate(tableIndex);
    for (int x = 0; x < maxX; ++x) {
        const int numerationId = pseTables::instance()->getTabletype(tableIndex)->numerationAtPos(x);
        if (numerationId >= 0 && numerationId < m_numerationItemList.size()) {
            targets[numerationId] = QPointF(x * m_width, -m_height * 3 / 4);
        }
    }
    for (int i = 0; i < m_numerationItemList.size(); ++i) {
        placeItem(m_numerationItemList.at(i), targets.value(i, QPointF(hiddenPoint())), animate, i);
    }
}

QPoint PeriodicTableStates::hiddenPoint() const
{
    return QPoint(-40, -400);
}

int PeriodicTableStates::maxNumerationItemXCoordinate(int tableIndex)
{
    const int maxTableLenght = pseTables::instance()->getTabletype(tableIndex)->tableSize().x();

    return maxTableLenght > m_numerationItemList.count() ? maxTableLenght : m_numerationItemList.count();
}

void PeriodicTableStates::setElementItemPositions(int tableIndex, bool animate)
{
    if (tableIndex < 0 || tableIndex >= pseTables::instance()->tables().count()) {
        return;
    }
    for (int i = 0; i < m_elementItemList.size(); ++i) {
        ElementItem *item = m_elementItemList.at(i);
        const int elementNumber = item->data(0).toInt();
        QPoint itemPosition = pseTables::instance()->getTabletype(tableIndex)->elementCoords(elementNumber);

        // put the not needed elements a bit away
        if (itemPosition.x() < 0) {
            itemPosition = hiddenPoint();
        }

        placeItem(item, QPointF((itemPosition.x()) * m_width, (itemPosition.y()) * m_height), animate, i);
    }
}

QRectF PeriodicTableStates::pseRect(int tableIndex) const
{
    const QPoint maxTableCoords = pseTables::instance()->getTabletype(tableIndex)->tableSize();

    const int x = maxTableCoords.x();

    // adding one for the numeration row.
    const int y = maxTableCoords.y() + 1;

    return QRectF(0, -m_height, x * m_width, y * m_height);
}

void PeriodicTableStates::setTableState(int tableIndex)
{
    if (tableIndex < 0 || tableIndex >= pseTables::instance()->tables().count()) {
        return;
    }
    if (m_group) {
        m_group->stop();
        delete m_group;
        m_group = nullptr;
    }
    m_currentTable = tableIndex;
    m_group = new QParallelAnimationGroup;
    setNumerationItemPositions(tableIndex, true);
    setElementItemPositions(tableIndex, true);
    m_group->start();
}

PeriodicTableStates::~PeriodicTableStates()
{
    if (m_group) {
        m_group->stop();
        delete m_group;
        m_group = nullptr;
    }
}
"""


def patch_periodic_states(root: Path) -> None:
    hdr = root / "src/psetable/periodictablestates.h"
    cpp = root / "src/psetable/periodictablestates.cpp"
    if "KALZIUM_ANDROID_STATE_MACHINE" in hdr.read_text(encoding="utf-8"):
        print("kalzium periodictablestates: already replaced")
        return
    hdr.write_text(PERIODIC_STATES_H, encoding="utf-8")
    cpp.write_text(PERIODIC_STATES_CPP, encoding="utf-8")
    print("kalzium periodictablestates: replaced QStateMachine with dependency-free animation switcher")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: patch_kalzium.py <kalzium-source-dir>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    if not (root / "CMakeLists.txt").is_file() or not (root / "src/main.cpp").is_file():
        print(f"ERROR: {root} does not look like Kalzium source", file=sys.stderr)
        return 1

    patch_root_cmake(root)
    patch_src_cmake(root)
    patch_libscience_cmake(root)
    patch_main_cpp(root)
    patch_kalzium_cpp(root)
    patch_periodic_states(root)
    patch_data_paths(root)
    print("Kalzium Android patches applied successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
