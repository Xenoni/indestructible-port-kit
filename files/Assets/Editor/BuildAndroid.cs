using System;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;

// Builds an Android APK (ARM64):
//   Unity -batchmode -quit -projectPath ... -buildTarget Android -executeMethod BuildAndroid.Build -androidOutput <folder>/Indestructible.apk
// Unity 6.6 no longer builds x86_64 for Android. On a PC it runs in the emulator on an x86_64
// "Google APIs" system image (API 30 or newer), which translates ARM64 apps.
// Switching the target re-imports assets, so run it in a reflink clone of the project, not the iOS one.
// Signed with Unity's debug key: install with "adb install -r <apk>".
public static class BuildAndroid
{
	private const string ApplicationId = "com.example.indestructible";

	public static void Build()
	{
		string[] args = Environment.GetCommandLineArgs();
		int i = Array.IndexOf(args, "-androidOutput");
		if (i < 0 || i + 1 >= args.Length)
		{
			throw new ArgumentException("Missing -androidOutput <folder>/<name>.apk");
		}
		PlayerSettings.SetScriptingBackend(NamedBuildTarget.Android, ScriptingImplementation.IL2CPP);
		PlayerSettings.SetApplicationIdentifier(NamedBuildTarget.Android, ApplicationId);
		PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
		PlayerSettings.Android.useCustomKeystore = false;
		// The project carries 0 from iOS, and Gradle wants a positive version code.
		PlayerSettings.Android.bundleVersionCode = Math.Max(1, PlayerSettings.Android.bundleVersionCode);
		EditorUserBuildSettings.buildAppBundle = false;
		string[] scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();
		BuildReport report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
		{
			scenes = scenes,
			locationPathName = args[i + 1],
			target = BuildTarget.Android,
			targetGroup = BuildTargetGroup.Android,
			options = BuildOptions.None
		});
		Debug.Log("BuildAndroid: " + report.summary.result + ", " + report.summary.totalErrors + " errors, " + scenes.Length + " scenes");
		if (report.summary.result != BuildResult.Succeeded)
		{
			EditorApplication.Exit(1);
		}
	}
}
