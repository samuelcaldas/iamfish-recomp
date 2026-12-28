// Batch-mode gate: build every shader of the project for Vulkan and GLES3 and list the compiler messages.
// Copied into a scratch project by scripts/check_urp_shaders.py.
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Rendering;
using UnityEngine;
using UnityEngine.Rendering;

public class ShaderCompileGate : IPreprocessShaders
{
    static readonly string[][] Kept =
    {
        new string[0],
        new[] { "LIGHTMAP_ON", "DIRLIGHTMAP_COMBINED", "SHADOWS_SHADOWMASK", "_MAIN_LIGHT_SHADOWS", "_ADDITIONAL_LIGHTS" },
        new[] { "_MAIN_LIGHT_SHADOWS", "_ADDITIONAL_LIGHTS", "_ADDITIONAL_LIGHT_SHADOWS", "_SHADOWS_SOFT" },
        new[] { "INSTANCING_ON" },
    };
    static readonly ShaderKeyword[] Known = Kept.SelectMany(set => set)
        .Concat(new[] { "_MAIN_LIGHT_SHADOWS_CASCADE", "LIGHTMAP_SHADOW_MIXING" })
        .Distinct().Select(name => new ShaderKeyword(name)).ToArray();
    static readonly List<string> Lines = new List<string>();

    public int callbackOrder { get { return 1000; } }

    public void OnProcessShader(Shader shader, ShaderSnippetData snippet, IList<ShaderCompilerData> data)
    {
        for (var index = data.Count - 1; index >= 0; index--)
            if (!IsKept(data[index].shaderKeywordSet))
                data.RemoveAt(index);
        foreach (var variant in data)
            Add("ok", AssetDatabase.GetAssetPath(shader), snippet.passName + "/" + variant.shaderCompilerPlatform + "/" + snippet.shaderType, 0, "");
    }

    static bool IsKept(ShaderKeywordSet set)
    {
        var active = Known.Where(set.IsEnabled).Select(ShaderKeyword.GetGlobalKeywordName).ToArray();
        return Kept.Any(kept => kept.Length == active.Length && !kept.Except(active).Any());
    }

    public static void Run()
    {
        PlayerSettings.colorSpace = ColorSpace.Linear;
        Build(BuildTarget.StandaloneLinux64, GraphicsDeviceType.Vulkan);
        Build(BuildTarget.Android, GraphicsDeviceType.OpenGLES3);
        File.WriteAllLines("Assets/result.tsv", Lines.ToArray());
    }

    static void Build(BuildTarget target, GraphicsDeviceType device)
    {
        var paths = AssetDatabase.FindAssets("t:Shader", new[] { "Assets" }).Select(AssetDatabase.GUIDToAssetPath).ToArray();
        PlayerSettings.SetUseDefaultGraphicsAPIs(target, false);
        PlayerSettings.SetGraphicsAPIs(target, new[] { device });
        var output = "Bundles/" + target;
        Directory.CreateDirectory(output);
        var bundle = new AssetBundleBuild { assetBundleName = "shaders", assetNames = paths };
        var manifest = BuildPipeline.BuildAssetBundles(output, new[] { bundle }, BuildAssetBundleOptions.ForceRebuildAssetBundle, target);
        if (manifest == null)
            Add("Error", "", device.ToString(), 0, "asset bundle build failed");
        foreach (var path in paths)
            foreach (var message in ShaderUtil.GetShaderMessages(AssetDatabase.LoadAssetAtPath<Shader>(path)))
                Add(message.severity.ToString(), path, device + "/" + message.platform, message.line, message.message);
    }

    static void Add(string severity, string path, string where, int line, string text)
    {
        Lines.Add(string.Join("\t", severity, path, where, line.ToString(), text.Replace('\n', ' ').Replace('\t', ' ')));
    }
}
