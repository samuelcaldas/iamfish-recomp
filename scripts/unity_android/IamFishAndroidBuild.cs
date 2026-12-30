// Editor-side Android player build for I Am Fish (ARM64, IL2CPP, OpenGL ES 3).
//
// Installed into Assets/Editor by scripts/build_unity_android.py and run headlessly with:
//   -buildTarget Android -executeMethod IamFishAndroidBuild.BuildAndroidPlayer
//     -iamfishAndroidOutput /work/build_out/IAmFish.apk [-iamfishBuildScenes all|0,2,...] [-iamfishBuildKind development|release]
//
// Only core UnityEditor APIs are used, so this file also compiles in the Linux build.
// The wrapper runs against a copy of ProjectSettings, so the settings below never reach the Linux build.
// Log lines use the [IamFishAndroidBuild] tag, which parse_unity_build_log reads.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;
using UnityEngine.Rendering;

public static class IamFishAndroidBuild
{
    private const string OutputPath = "/work/build_out/IAmFish.apk";
    private const string PackageId = "com.example.iamfishport";
    private const string Tag = "[IamFishAndroidBuild]";

    public static void BuildAndroidPlayer()
    {
        try
        {
            Run();
        }
        catch (Exception ex)
        {
            Debug.LogError($"{Tag} Unhandled build exception: {ex}");
            EditorApplication.Exit(1);
        }
    }

    private static void Run()
    {
        string output = ReadArgument("-iamfishAndroidOutput");
        if (output != OutputPath)
        {
            throw new InvalidOperationException("Use the managed Android build wrapper.");
        }
        if (EditorUserBuildSettings.activeBuildTarget != BuildTarget.Android)
        {
            throw new InvalidOperationException("Start Unity with -buildTarget Android.");
        }
        string[] scenes = SelectScenes(ReadArgument("-iamfishBuildScenes"));
        if (scenes.Length == 0)
        {
            Debug.LogError($"{Tag} No enabled scenes in EditorBuildSettings.scenes.");
            EditorApplication.Exit(1);
            return;
        }

        bool development = ReadArgument("-iamfishBuildKind") != "release";
        IamFishUrpSetup.ConfigureUrp();
        ConfigureSdkTools();
        ConfigurePlayer(development);

        Debug.Log($"{Tag} Building Android ARM64 IL2CPP -> {output} (scenes={scenes.Length}, development={development})");
        var options = new BuildPlayerOptions
        {
            scenes = scenes,
            locationPathName = output,
            target = BuildTarget.Android,
            targetGroup = BuildTargetGroup.Android,
            options = development ? BuildOptions.Development : BuildOptions.None,
            extraScriptingDefines = new[] { "DISABLESTEAMWORKS" }
        };

        BuildReport report = BuildPipeline.BuildPlayer(options);
        BuildSummary summary = report.summary;
        Debug.Log($"{Tag} BuildSummary result={summary.result} totalErrors={summary.totalErrors} totalWarnings={summary.totalWarnings} totalSize={summary.totalSize} outputPath={summary.outputPath}");
        LogStepMessages(report, summary.result);
        EditorApplication.Exit(summary.result == BuildResult.Succeeded ? 0 : 1);
    }

    private static string ReadArgument(string name)
    {
        string[] args = Environment.GetCommandLineArgs();
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (args[i] == name)
            {
                return args[i + 1];
            }
        }
        return null;
    }

    private static string[] SelectScenes(string filter)
    {
        var enabled = new List<string>();
        foreach (EditorBuildSettingsScene scene in EditorBuildSettings.scenes)
        {
            if (scene != null && scene.enabled && !string.IsNullOrEmpty(scene.path))
            {
                enabled.Add(scene.path);
            }
        }
        if (string.IsNullOrWhiteSpace(filter) || string.Equals(filter.Trim(), "all", StringComparison.OrdinalIgnoreCase))
        {
            return enabled.ToArray();
        }
        var selected = new List<string>();
        foreach (string token in filter.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries))
        {
            if (int.TryParse(token.Trim(), out int index) && index >= 0 && index < enabled.Count)
            {
                selected.Add(enabled[index]);
            }
        }
        return selected.ToArray();
    }

    // The SDK, NDK and JDK are the copies bundled with this editor. Paths come from the editor
    // itself, so they stay valid inside the sandbox where the editor is mounted at /opt/unity/Editor.
    private static void ConfigureSdkTools()
    {
        string player = Path.Combine(EditorApplication.applicationContentsPath, "PlaybackEngines", "AndroidPlayer");
        string sdk = Path.Combine(player, "SDK");
        string ndk = Path.Combine(player, "NDK");
        string jdk = Path.Combine(player, "OpenJDK");
        foreach (string folder in new[] { sdk, ndk, jdk })
        {
            if (!Directory.Exists(folder))
            {
                throw new DirectoryNotFoundException($"Bundled Android tool folder is missing: {folder}");
            }
        }
        EditorPrefs.SetString("AndroidSdkRoot", sdk);
        EditorPrefs.SetString("AndroidNdkRootR19", ndk);
        EditorPrefs.SetString("JdkPath", jdk);
        EditorPrefs.SetBool("JdkUseEmbedded", true);
    }

    private static void ConfigurePlayer(bool development)
    {
        // Master optimises across the whole program, at the price of a longer build.
        PlayerSettings.SetIl2CppCompilerConfiguration(BuildTargetGroup.Android,
            development ? Il2CppCompilerConfiguration.Release : Il2CppCompilerConfiguration.Master);
        PlayerSettings.SetScriptingBackend(BuildTargetGroup.Android, ScriptingImplementation.IL2CPP);
        PlayerSettings.SetApiCompatibilityLevel(BuildTargetGroup.Android, ApiCompatibilityLevel.NET_4_6);
        PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
        PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.Android, false);
        PlayerSettings.SetGraphicsAPIs(BuildTarget.Android, new[] { GraphicsDeviceType.OpenGLES3 });
        PlayerSettings.SetMobileMTRendering(BuildTargetGroup.Android, true);
        PlayerSettings.colorSpace = ColorSpace.Linear;
        UseFullHdrLightmaps();
        PlayerSettings.defaultInterfaceOrientation = UIOrientation.LandscapeLeft;
        PlayerSettings.SetApplicationIdentifier(BuildTargetGroup.Android, PackageId);
        PlayerSettings.Android.minSdkVersion = AndroidSdkVersions.AndroidApiLevel24;
        PlayerSettings.Android.targetSdkVersion = AndroidSdkVersions.AndroidApiLevel30;
        // The extracted project has version code 0, and Gradle accepts only positive numbers.
        PlayerSettings.Android.bundleVersionCode = Math.Max(1, PlayerSettings.Android.bundleVersionCode);
        PlayerSettings.Android.useAPKExpansionFiles = true;
        EditorUserBuildSettings.androidBuildSystem = AndroidBuildSystem.Gradle;
        EditorUserBuildSettings.androidBuildSubtarget = MobileTextureSubtarget.ASTC;
        EditorUserBuildSettings.development = development;
        UseGameIcon();
    }

    // scripts/extract_game_icon.py put the pictures there. Kinds with two layers are cut to the phone's own shape.
    private static void UseGameIcon()
    {
        Texture2D whole = LoadIcon("icon.png");
        var layers = new[] { LoadIcon("back.png"), LoadIcon("front.png") };
        foreach (PlatformIconKind kind in PlayerSettings.GetSupportedIconKindsForPlatform(BuildTargetGroup.Android))
        {
            PlatformIcon[] icons = PlayerSettings.GetPlatformIcons(BuildTargetGroup.Android, kind);
            foreach (PlatformIcon icon in icons)
            {
                icon.SetTextures(icon.maxLayerCount > 1 ? layers : new[] { whole });
            }
            PlayerSettings.SetPlatformIcons(BuildTargetGroup.Android, kind, icons);
        }
    }

    private static Texture2D LoadIcon(string name)
    {
        string path = "Assets/IamFishIcon/" + name;
        AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
        if (!(AssetImporter.GetAtPath(path) is TextureImporter importer))
        {
            throw new System.IO.FileNotFoundException("missing icon", path);
        }
        importer.mipmapEnabled = false;
        importer.npotScale = TextureImporterNPOTScale.None;
        importer.textureCompression = TextureImporterCompression.Uncompressed;
        importer.SaveAndReimport();
        return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
    }

    // The Android default stores lightmaps in a limited range, and the converted baked light is HDR.
    // Unity 2020.3 keeps this setting internal, so it is reached by name and a missing name stops the build.
    private static void UseFullHdrLightmaps()
    {
        const BindingFlags Internal = BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public;
        MethodInfo set = typeof(PlayerSettings).GetMethod("SetLightmapEncodingQualityForPlatformGroup", Internal);
        MethodInfo get = typeof(PlayerSettings).GetMethod("GetLightmapEncodingQualityForPlatformGroup", Internal);
        if (set == null || get == null)
        {
            throw new MissingMethodException(nameof(PlayerSettings), "SetLightmapEncodingQualityForPlatformGroup");
        }
        object high = Enum.Parse(set.GetParameters()[1].ParameterType, "High");
        set.Invoke(null, new[] { BuildTargetGroup.Android, high });
        object current = get.Invoke(null, new object[] { BuildTargetGroup.Android });
        Debug.Log($"[IamFishAndroidBuild] lightmap encoding={current}");
    }

    private static void LogStepMessages(BuildReport report, BuildResult result)
    {
        if (report.steps == null)
        {
            return;
        }
        foreach (BuildStep step in report.steps)
        {
            if (step.messages == null)
            {
                continue;
            }
            foreach (BuildStepMessage message in step.messages)
            {
                bool failed = message.type == LogType.Error || message.type == LogType.Exception || message.type == LogType.Assert;
                if (!failed)
                {
                    continue;
                }
                if (result == BuildResult.Succeeded)
                {
                    Debug.LogWarning($"{Tag} BuildStepDiagnostic step={step.name} type={message.type}: {message.content}");
                }
                else
                {
                    Debug.LogError($"{Tag} BuildStepError step={step.name} type={message.type}: {message.content}");
                }
            }
        }
    }
}

#if UNITY_ANDROID
// Gradle checks the Java style of release builds with tools that it downloads. The Java code is Unity's own.
public sealed class IamFishAndroidGradle : UnityEditor.Android.IPostGenerateGradleAndroidProject
{
    private const string SkipCheck = "\nandroid { lintOptions { checkReleaseBuilds false } }\n";

    public int callbackOrder => 0;

    public void OnPostGenerateGradleAndroidProject(string path)
    {
        string launcher = Path.Combine(Directory.GetParent(path).FullName, "launcher", "build.gradle");
        if (!File.Exists(launcher))
        {
            throw new FileNotFoundException("The Gradle project has no launcher.", launcher);
        }
        if (!File.ReadAllText(launcher).Contains("checkReleaseBuilds false"))
        {
            File.AppendAllText(launcher, SkipCheck);
        }
    }
}
#endif
