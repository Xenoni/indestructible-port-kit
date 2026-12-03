#!/usr/bin/env bash
# Builds the iOS app (.ipa) of the port on Linux, from the project tools/port.py made:
#   1. Unity exports the Xcode project               -> <out>/Xcode
#   2. il2cpp compiles the game's C++                -> <out>/Native
#   3. the Xcode project is adapted for xtool        -> <out>/Xcode-Linux
#   4. xtool 2.0 builds and signs the IPA            -> <out>/Xcode-Linux/xtool/Indestructible.ipa
#   5. (optional) xtool installs it over USB
#
# Usage: ios/build_ios.sh --project <ExportedProject> --icons <ios-icons> --out <new folder>
#                         --bundle-id <your.bundle.id> [--clang-dir <dir>] [--debug] [--install]
#   --bundle-id   an identifier of your own (for example com.yourname.indestructible); xtool signs the
#                 app with your Apple account under it
#   --clang-dir   folder with clang, clang++ and llvm-ar able to target arm64-apple-ios (for example a
#                 Swift toolchain's usr/bin); default: the folder of the clang on your PATH
#
# Environment: UNITY (Unity 6000.6.10f1 editor), XTOOL_BETA (xtool 2.0 beta AppImage, needed for the
# build), XTOOL (xtool used to install; default: xtool), IOS_SDK (iPhoneOS.sdk; default: the one
# 'xtool setup' installs).
set -euo pipefail

KIT_IOS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UNITY="${UNITY:-$HOME/Unity/Hub/Editor/6000.6.10f1/Editor/Unity}"
IL2CPP="$(dirname "$UNITY")/Data/il2cpp/build/deploy/il2cpp"
XTOOL_BETA="${XTOOL_BETA:-}"
XTOOL="${XTOOL:-xtool}"
IOS_SDK="${IOS_SDK:-$HOME/.config/xtool/darwin.xtoolsdk/Xcode.app/Contents/Developer/Platforms/iPhoneOS.platform/Developer/SDKs/iPhoneOS.sdk}"

PROJECT=""; ICONS=""; OUT=""; BUNDLE_ID=""; CLANG_DIR=""
INSTALL=0; CONFIG=Release
while [ $# -gt 0 ]; do
  case "$1" in
    --project) PROJECT="$2"; shift 2;;
    --icons) ICONS="$2"; shift 2;;
    --out) OUT="$2"; shift 2;;
    --bundle-id) BUNDLE_ID="$2"; shift 2;;
    --clang-dir) CLANG_DIR="$2"; shift 2;;
    --install) INSTALL=1; shift;;
    --debug) CONFIG=Debug; shift;;
    -h|--help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0;;
    *) echo "Unknown option: $1 (see --help)" >&2; exit 2;;
  esac
done

step() { printf '\n== %s\n' "$*"; }
die() { echo "ERROR: $*" >&2; exit 1; }

# --- Checks -------------------------------------------------------------------
[ -n "$PROJECT" ] && [ -n "$ICONS" ] && [ -n "$OUT" ] && [ -n "$BUNDLE_ID" ] || die "--project, --icons, --out and --bundle-id are needed (see --help)"
[ -d "$PROJECT/Assets" ] || die "$PROJECT is not a Unity project"
[ -f "$ICONS/IndestructibleHomeIcon.png" ] || die "no icons in $ICONS (tools/make_icons.py makes them)"
[ ! -e "$OUT" ] || die "$OUT already exists; give a new folder"
[[ "$BUNDLE_ID" =~ ^[A-Za-z0-9.-]+$ ]] || die "the bundle id may only have letters, digits, dots and hyphens"
[ -x "$UNITY" ] || die "Unity not found at $UNITY (set UNITY=...)"
[ -x "$IL2CPP" ] || die "il2cpp not found at $IL2CPP (install Unity's iOS Build Support module)"
[ -n "$XTOOL_BETA" ] && [ -f "$XTOOL_BETA" ] || die "set XTOOL_BETA to the xtool 2.0 beta AppImage"
[ -d "$IOS_SDK" ] || die "iOS SDK not found at $IOS_SDK (run 'xtool setup' or set IOS_SDK=...)"
if [ -z "$CLANG_DIR" ]; then
  command -v clang >/dev/null || die "no clang on your PATH; give --clang-dir"
  CLANG_DIR="$(dirname "$(command -v clang)")"
fi
for tool in clang llvm-ar; do
  [ -x "$CLANG_DIR/$tool" ] || die "$CLANG_DIR/$tool not found"
done
command -v python3 >/dev/null || die "python3 is needed"
if ps -eo comm=,args= | awk '$1 == "Unity"' | grep -qiF -- "$(cd "$PROJECT" && pwd)"; then
  die "the Unity editor has the project open; close it first"
fi

mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
PROJECT="$(cd "$PROJECT" && pwd)"
[[ "$OUT" != *" "* ]] || die "il2cpp can't use a folder with spaces: $OUT"
XCODE="$OUT/Xcode"; NATIVE="$OUT/Native"; XCODE_LINUX="$OUT/Xcode-Linux"; TOOLCHAIN="$OUT/toolchain"
CONFIG_LOWER="$(echo "$CONFIG" | tr '[:upper:]' '[:lower:]')"
echo "Building $CONFIG with bundle id $BUNDLE_ID"

# --- Toolchain wrappers for il2cpp ---------------------------------------------
# il2cpp passes -arch and -mios-version-min but no target triple, and calls Apple's libtool.
mkdir -p "$TOOLCHAIN/usr/bin"
cat > "$TOOLCHAIN/usr/bin/clang" <<EOF
#!/bin/sh
exec "$CLANG_DIR/clang" -target arm64-apple-ios11.0 "\$@"
EOF
cat > "$TOOLCHAIN/usr/bin/clang++" <<EOF
#!/bin/sh
exec "$CLANG_DIR/clang" --driver-mode=g++ -target arm64-apple-ios11.0 "\$@"
EOF
cat > "$TOOLCHAIN/usr/bin/libtool" <<EOF
#!/bin/sh
# Stand-in for Apple's libtool as il2cpp uses it: libtool -arch_only arm64 -static -filelist F -o OUT
out=; list=
while [ \$# -gt 0 ]; do
  case "\$1" in
    -o) out="\$2"; shift 2;;
    -filelist) list="\$2"; shift 2;;
    -arch_only) shift 2;;
    -static) shift;;
    *) break;;
  esac
done
[ -n "\$out" ] && [ -n "\$list" ] || { echo "libtool: unsupported usage" >&2; exit 1; }
rm -f "\$out"
exec "$CLANG_DIR/llvm-ar" crs --format=darwin "\$out" \$(cat "\$list") "\$@"
EOF
chmod +x "$TOOLCHAIN/usr/bin/"*

# --- 1. Unity export ----------------------------------------------------------
step "1/5 Unity export -> $XCODE"
"$UNITY" -batchmode -quit -nographics -projectPath "$PROJECT" -buildTarget iOS \
  -executeMethod BuildIOS.Export -xcodeOutput "$XCODE" -logFile "$OUT/unity-export.log" \
  || die "Unity export failed, see $OUT/unity-export.log"

# --- 2. il2cpp ----------------------------------------------------------------
step "2/5 il2cpp ($CONFIG) -> $NATIVE"
mkdir -p "$NATIVE"
(
  cd "$XCODE"
  "$IL2CPP" --compile-cpp --platform=iOS --architecture=arm64 --configuration="$CONFIG" \
    --baselib-directory=Libraries --incremental-g-c-time-slice=3 --dotnetprofile=unityaot-macos \
    --print-command-line --static-lib-il2-cpp \
    --generatedcppdir=Il2CppOutputProject/Source/il2cppOutput --custom-il2-cpp-root=Il2CppOutputProject/IL2CPP \
    --outputpath="$NATIVE/libGameAssembly.a" --cachedirectory="$OUT/il2cpp-cache-$CONFIG_LOWER" \
    --tool-chain-path="$TOOLCHAIN" --sysroot-path="$IOS_SDK"
) > "$OUT/il2cpp-build.log" 2>&1 || die "il2cpp failed, see $OUT/il2cpp-build.log"

# --- 3. Xcode project for Linux -----------------------------------------------
step "3/5 Xcode project for xtool -> $XCODE_LINUX"
cp -a "$XCODE" "$XCODE_LINUX"
python3 -I "$KIT_IOS/xcode_linux.py" "$XCODE_LINUX" Native "$BUNDLE_ID"
cp -r "$KIT_IOS/xcode-linux-template/." "$XCODE_LINUX/"
cp "$ICONS/IndestructibleHomeIcon.png" "$XCODE_LINUX/"
cp "$ICONS"/*.png "$XCODE_LINUX/Unity-iPhone/Images.xcassets/AppIcon.appiconset/"

# --- 4. IPA -------------------------------------------------------------------
step "4/5 xtool build ($CONFIG_LOWER)"
(
  cd "$XCODE_LINUX"
  APPIMAGE_EXTRACT_AND_RUN=1 "$XTOOL_BETA" dev build --scheme Unity-iPhone --configuration "$CONFIG_LOWER" --ipa
) > "$OUT/xtool-build.log" 2>&1 || die "xtool build failed, see $OUT/xtool-build.log"
IPA="$XCODE_LINUX/xtool/Indestructible.ipa"
[ -f "$IPA" ] || die "no IPA was made, see $OUT/xtool-build.log"
echo "   $(du -h "$IPA" | cut -f1)	$IPA"

# --- 5. Install ---------------------------------------------------------------
if [ "$INSTALL" = 1 ]; then
  step "5/5 install over USB"
  APPIMAGE_EXTRACT_AND_RUN=1 "$XTOOL" install --usb "$IPA"
else
  step "5/5 install skipped (use --install)"
  echo "   APPIMAGE_EXTRACT_AND_RUN=1 $XTOOL install --usb $IPA"
fi
