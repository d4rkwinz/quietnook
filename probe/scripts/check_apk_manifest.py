"""M0 probe: check the merged manifest of the release APK. Probe only; not an app command.

Usage:
  python3 -I probe/scripts/check_apk_manifest.py <app-release.apk>
  python3 -I probe/scripts/check_apk_manifest.py --xml <manifest printed by apkanalyzer>

With an APK it runs `apkanalyzer manifest print` from $ANDROID_HOME/cmdline-tools/latest/bin
(or from PATH). The rules are those of criterion apk-manifest-exact in
.dev/changes/probe-audio-service/criteria.json. Prints one line per rule and exits 1 when any
rule fails. Standard library only.
"""
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

A = "{http://schemas.android.com/apk/res/android}"
PACKAGE = "quietnook.internal.probe.nativeshell"
SERVICE = "quietnook.probe.engine.session.ProbeSessionService"
PROVIDER = "quietnook.probe.engine.export.ProbeExportProvider"
DUMP = "android.permission.DUMP"

WANT_PERMISSIONS = sorted([
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK",
    PACKAGE + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION",
])
WANT_EXPORTED = sorted([
    "activity quietnook.probe.app.ProbeActivity None",
    "receiver quietnook.probe.engine.command.ProbeCommandReceiver " + DUMP,
    "provider " + PROVIDER + " " + DUMP,
    "receiver androidx.profileinstaller.ProfileInstallReceiver " + DUMP,
])


def manifest_text(argv):
    if len(argv) == 3 and argv[1] == "--xml":
        with open(argv[2], encoding="utf-8") as f:
            return f.read()
    if len(argv) != 2:
        sys.exit(__doc__)
    tool = None
    home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if home:
        candidate = os.path.join(home, "cmdline-tools", "latest", "bin", "apkanalyzer")
        if os.path.isfile(candidate):
            tool = candidate
    tool = tool or shutil.which("apkanalyzer")
    if not tool:
        sys.exit("apkanalyzer not found: set ANDROID_HOME")
    return subprocess.run([tool, "manifest", "print", argv[1]], capture_output=True, text=True, check=True).stdout


def get(e, name):
    return e.get(A + name)


def rules(root):
    app = root.find("application")
    if app is None:
        return [("an application element", False, "")]
    perms = sorted(get(e, "name") for e in root.iter("uses-permission"))
    exported = sorted(
        "%s %s %s" % (c.tag, get(c, "name"), get(c, "permission"))
        for c in app
        if get(c, "exported") == "true"
    )
    services = [c for c in app.iter("service") if get(c, "name") == SERVICE]
    actions = [get(a, "name") for s in services for a in s.iter("action")]
    providers = [c for c in app.iter("provider") if get(c, "name") == PROVIDER]
    all_actions = [get(a, "name") for a in root.iter("action")]
    return [
        ("package is " + PACKAGE, root.get("package") == PACKAGE, root.get("package")),
        ("permissions exactly as declared", perms == WANT_PERMISSIONS, perms),
        ("no uses-permission-sdk-23", not list(root.iter("uses-permission-sdk-23")), ""),
        ("backup off", get(app, "allowBackup") == "false", get(app, "allowBackup")),
        ("not debuggable", get(app, "debuggable") in (None, "false"), get(app, "debuggable")),
        ("data extraction rules set", get(app, "dataExtractionRules") is not None, get(app, "dataExtractionRules")),
        ("exported components exactly as declared", exported == WANT_EXPORTED, exported),
        (
            "session service not exported, mediaPlayback, one media3 action",
            len(services) == 1
            and get(services[0], "exported") == "false"
            and str(get(services[0], "foregroundServiceType")).lower() in ("mediaplayback", "2", "0x2", "0x00000002")
            and actions == ["androidx.media3.session.MediaSessionService"],
            actions,
        ),
        (
            "provider authority and no URI grants",
            len(providers) == 1
            and get(providers[0], "authorities") == PACKAGE + ".probe"
            and get(providers[0], "grantUriPermissions") in (None, "false"),
            [get(p, "authorities") for p in providers],
        ),
        ("no BluetoothValidationActivity", not any("BluetoothValidationActivity" in str(get(c, "name")) for c in app.iter("activity")), ""),
        ("no MEDIA_BUTTON action", "android.intent.action.MEDIA_BUTTON" not in all_actions, ""),
        ("no MediaBrowserService action", "android.media.browse.MediaBrowserService" not in all_actions, ""),
    ]


def main(argv):
    root = ET.fromstring(manifest_text(argv))
    failed = 0
    for name, ok, seen in rules(root):
        print("%s %s%s" % ("OK  " if ok else "FAIL", name, "" if ok else ": %s" % (seen,)))
        failed += 0 if ok else 1
    print("MANIFEST %s" % ("OK" if failed == 0 else "BAD (%d rules failed)" % failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
