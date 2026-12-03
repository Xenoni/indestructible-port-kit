#!/usr/bin/env python3
"""Step 2 of 2 of the particle conversion: run unity/ConvertLegacyParticles.cs in the Unity editor.

    python3 -I tools/convert_particles.py --unity <Unity 6000.6.10f1 editor> --project <ExportedProject>
                                          --particles <particles.json from extract_particles.py>

Unity must be closed. The first run imports the whole project, which takes a while. The editor script is
put in the project for the run and taken out afterwards. Safe to run again.
"""
import argparse
import os
import shutil
import subprocess
import sys

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--unity", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--particles", required=True)
    parser.add_argument("--log", help="Unity log file (default: next to the particles file)")
    args = parser.parse_args()
    log = args.log or os.path.join(os.path.dirname(os.path.abspath(args.particles)), "unity-particles.log")
    editor = os.path.join(args.project, "Assets", "Editor", "PortKit")
    os.makedirs(editor, exist_ok=True)
    shutil.copyfile(os.path.join(KIT, "unity", "ConvertLegacyParticles.cs"),
                    os.path.join(editor, "ConvertLegacyParticles.cs"))
    try:
        result = subprocess.run([args.unity, "-batchmode", "-nographics", "-quit",
                                 "-projectPath", os.path.abspath(args.project),
                                 "-executeMethod", "ConvertLegacyParticles.Run",
                                 "-particlesJson", os.path.abspath(args.particles), "-logFile", log])
    finally:
        shutil.rmtree(editor, ignore_errors=True)
        if os.path.exists(editor + ".meta"):
            os.remove(editor + ".meta")
    if result.returncode != 0:
        sys.exit("The particle conversion failed; see %s" % log)
    print("Particle effects converted.")


if __name__ == "__main__":
    main()
