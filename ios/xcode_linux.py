#!/usr/bin/env python3
"""Adapt the Xcode project Unity exports so xtool 2.0 can build it on Linux.

    python3 -I ios/xcode_linux.py <Xcode project copy> <native folder name> <bundle id>

Edits Unity-iPhone.xcodeproj/project.pbxproj by matching its content, and stops if a pattern doesn't
match the expected number of times (a different Unity version would export something else):
  - libGameAssembly.a and il2cpp.a are linked prebuilt from ../<native folder> (il2cpp --compile-cpp);
  - no asset catalog or storyboards, which xtool can't compile: the app uses the loose
    IndestructibleHomeIcon.png instead;
  - no embedded UnityRuntime.framework and no dependency on the UnityFramework target;
  - the app gets your bundle identifier.
"""
import re
import sys


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    folder, native, bundle = sys.argv[1:4]
    path = folder + "/Unity-iPhone.xcodeproj/project.pbxproj"
    with open(path, encoding="utf-8") as f:
        text = f.read()

    def sub(pattern, replacement, expected=None):
        nonlocal text
        text, count = re.subn(pattern, replacement, text)
        if expected is not None and count != expected:
            sys.exit("xcode_linux.py: %r matched %d times, expected %d" % (pattern, count, expected))

    # Asset catalog -> loose icon
    sub(r"/\* Images\.xcassets in Resources \*/ = \{isa = PBXBuildFile; fileRef = (\w+) /\* Images\.xcassets \*/; \};",
        r"/* IndestructibleHomeIcon.png in Resources */ = {isa = PBXBuildFile; fileRef = \1 /* IndestructibleHomeIcon.png */; };", 1)
    sub(r'/\* Images\.xcassets \*/ = \{isa = PBXFileReference; lastKnownFileType = folder\.assetcatalog; name = Images\.xcassets; path = "Unity-iPhone/Images\.xcassets"; sourceTree = "<group>"; \};',
        '/* IndestructibleHomeIcon.png */ = {isa = PBXFileReference; lastKnownFileType = image.png; name = IndestructibleHomeIcon.png; path = "IndestructibleHomeIcon.png"; sourceTree = "<group>"; };', 1)
    sub(r"(\t\t\t\t\w+ )/\* Images\.xcassets \*/,", r"\1/* IndestructibleHomeIcon.png */,", 1)
    sub(r"(\t\t\t\t\w+ )/\* Images\.xcassets in Resources \*/,", r"\1/* IndestructibleHomeIcon.png in Resources */,", 1)
    # Storyboards out of the resources
    sub(r"\n\t\t\t\t\w+ /\* LaunchScreen-iP(?:hone|ad)\.storyboard in Resources \*/,", "", 2)
    sub(r"\n\t\t\t\tASSETCATALOG_COMPILER_(?:APPICON|LAUNCHIMAGE)_NAME = [^;]*;", "")
    # Frameworks
    sub(r"\n\t\t\t\t\w+ /\* UnityRuntime\.framework in Embed Frameworks \*/,", "", 1)
    sub(r"(dependencies = \(\n)\t\t\t\t\w+ /\* PBXTargetDependency \*/,\n(\t\t\t\);\n\t\t\tname = UnityFramework;)", r"\1\2", 1)
    # Prebuilt libraries
    sub(r"path = libGameAssembly\.a; sourceTree = BUILT_PRODUCTS_DIR;",
        'path = "../%s/libGameAssembly.a"; sourceTree = SOURCE_ROOT;' % native, 1)
    sub(r'(\t+)("\$\(PROJECT_DIR\)/Libraries",\n)', lambda m: m[1] + m[2] + m[1] + '"$(PROJECT_DIR)/../%s",\n' % native)
    sub(r'"\\"\$CONFIGURATION_BUILD_DIR/il2cpp\.a\\""', '"\\\\"$SRCROOT/../%s/il2cpp.a\\\\""' % native)
    # The app's bundle identifier (Unity's own targets keep theirs), in its four build configurations
    sub(r'PRODUCT_BUNDLE_IDENTIFIER = (?!"?com\.unity3d\.)[^;]+;', "PRODUCT_BUNDLE_IDENTIFIER = %s;" % bundle, 4)

    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    main()
