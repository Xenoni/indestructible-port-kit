using System;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

// Builds the game for web browsers (WebGL 2), single player only: a browser can't open the raw TCP
// connections that local multiplayer uses, nor host a match.
//   Unity -batchmode -quit -projectPath ... -buildTarget WebGL -executeMethod BuildWeb.Build -webOutput <folder>
// The files are left uncompressed so any static file server works, e.g. "python3 -m http.server" in <folder>.
// Switching the target re-imports assets, so run it in a reflink clone of the project, not the iOS one.
public static class BuildWeb
{
	public static void Build()
	{
		string[] args = Environment.GetCommandLineArgs();
		int i = Array.IndexOf(args, "-webOutput");
		if (i < 0 || i + 1 >= args.Length)
		{
			throw new ArgumentException("Missing -webOutput <folder>");
		}
		PlayerSettings.WebGL.compressionFormat = WebGLCompressionFormat.Disabled;
		PlayerSettings.WebGL.dataCaching = true;
		// The page's canvas; the default 600x450 (4:3) left the game small and letterboxed.
		PlayerSettings.defaultWebScreenWidth = 1280;
		PlayerSettings.defaultWebScreenHeight = 720;
		string[] scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();
		BuildReport report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
		{
			scenes = scenes,
			locationPathName = args[i + 1],
			target = BuildTarget.WebGL,
			targetGroup = BuildTargetGroup.WebGL,
			options = BuildOptions.None
		});
		Debug.Log("BuildWeb: " + report.summary.result + ", " + report.summary.totalErrors + " errors, " + scenes.Length + " scenes");
		if (report.summary.result != BuildResult.Succeeded)
		{
			EditorApplication.Exit(1);
		}
	}
}
