using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;

// Builds the Windows and macOS players from Linux (Mono: IL2CPP for these targets needs their own OS):
//   Unity -batchmode -quit -projectPath ... -buildTarget Win64 -executeMethod BuildDesktop.Windows -desktopOutput <folder>/Indestructible.exe
//   Unity -batchmode -quit -projectPath ... -buildTarget OSXUniversal -executeMethod BuildDesktop.Mac -desktopOutput <folder>/Indestructible.app
// The Mac app is universal (Intel and Apple silicon) and unsigned: the first time, open it with right click > Open.
// Switching the target re-imports assets, so run it in a reflink clone of the project, not the iOS one.
public static class BuildDesktop
{
	public static void Windows()
	{
		Build(BuildTarget.StandaloneWindows64);
	}

	public static void Mac()
	{
		EditorUserBuildSettings.SetPlatformSettings("Standalone", "OSXUniversal", "Architecture", "x64ARM64");
		// A folder named *.bundle is taken for a macOS plugin, and the build fails when it holds no executable.
		// The game has one, Resources/tapjoyresources.bundle (two images of the defunct Tapjoy ad SDK).
		foreach (PluginImporter plugin in PluginImporter.GetAllImporters())
		{
			if (plugin.assetPath.EndsWith(".bundle") && !Directory.Exists(Path.Combine(plugin.assetPath, "Contents/MacOS")) && plugin.GetCompatibleWithPlatform(BuildTarget.StandaloneOSX))
			{
				plugin.SetCompatibleWithPlatform(BuildTarget.StandaloneOSX, false);
				plugin.SaveAndReimport();
				Debug.Log("BuildDesktop: left out of the Mac build: " + plugin.assetPath);
			}
		}
		Build(BuildTarget.StandaloneOSX);
	}

	private static void Build(BuildTarget target)
	{
		string[] args = Environment.GetCommandLineArgs();
		int i = Array.IndexOf(args, "-desktopOutput");
		if (i < 0 || i + 1 >= args.Length)
		{
			throw new ArgumentException("Missing -desktopOutput <path>");
		}
		PlayerSettings.SetScriptingBackend(NamedBuildTarget.Standalone, ScriptingImplementation.Mono2x);
		string[] scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();
		BuildReport report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
		{
			scenes = scenes,
			locationPathName = args[i + 1],
			target = target,
			targetGroup = BuildTargetGroup.Standalone,
			options = BuildOptions.None
		});
		Debug.Log("BuildDesktop " + target + ": " + report.summary.result + ", " + report.summary.totalErrors + " errors, " + scenes.Length + " scenes");
		if (report.summary.result != BuildResult.Succeeded)
		{
			EditorApplication.Exit(1);
		}
	}
}
