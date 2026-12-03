using System;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

// Builds a Linux desktop player, used as the second device when testing local Wi-Fi multiplayer:
//   Unity -batchmode -quit -projectPath ... -buildTarget Linux64 -executeMethod BuildLinux.Build -linuxOutput <folder>/Indestructible.x86_64
// Switching the target re-imports assets, so run it in a reflink clone of the project, not the iOS one.
public static class BuildLinux
{
	public static void Build()
	{
		string[] args = Environment.GetCommandLineArgs();
		int i = Array.IndexOf(args, "-linuxOutput");
		if (i < 0 || i + 1 >= args.Length)
		{
			throw new ArgumentException("Missing -linuxOutput <folder>/<name>.x86_64");
		}
		string[] scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();
		BuildReport report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
		{
			scenes = scenes,
			locationPathName = args[i + 1],
			target = BuildTarget.StandaloneLinux64,
			targetGroup = BuildTargetGroup.Standalone,
			options = BuildOptions.None
		});
		Debug.Log("BuildLinux: " + report.summary.result + ", " + report.summary.totalErrors + " errors, " + scenes.Length + " scenes");
		if (report.summary.result != BuildResult.Succeeded)
		{
			EditorApplication.Exit(1);
		}
	}
}
