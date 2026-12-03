using System;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

// Exports the iOS Xcode project from the command line:
//   Unity -batchmode -quit -projectPath ... -buildTarget iOS -executeMethod BuildIOS.Export -xcodeOutput <folder>
// Use an absolute path for <folder>: a relative one is resolved against the project folder.
// The native compile (il2cpp) and the packaging with xtool happen afterwards, outside Unity.
public static class BuildIOS
{
	public static void Export()
	{
		string[] args = Environment.GetCommandLineArgs();
		int i = Array.IndexOf(args, "-xcodeOutput");
		if (i < 0 || i + 1 >= args.Length)
		{
			throw new ArgumentException("Missing -xcodeOutput <folder>");
		}
		string[] scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();
		BuildReport report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
		{
			scenes = scenes,
			locationPathName = args[i + 1],
			target = BuildTarget.iOS,
			targetGroup = BuildTargetGroup.iOS,
			options = BuildOptions.None
		});
		Debug.Log("BuildIOS: " + report.summary.result + ", " + report.summary.totalErrors + " errors, " + scenes.Length + " scenes");
		if (report.summary.result != BuildResult.Succeeded)
		{
			EditorApplication.Exit(1);
		}
	}
}
