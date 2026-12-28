"""Synthetic Unity project for the Android runtime tests (no decompiled game code)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from android_runtime.fixes import REWIRED_PATCH, VERSIONING_PATCH  # noqa: E402
from prepare_unity_project import WWISE_NATIVE_GUARD  # noqa: E402

SETTINGS = """Foo:
  scriptingDefineSymbols:
    1: UNITY_POST_PROCESSING_STACK_V2
    7: UNITY_POST_PROCESSING_STACK_V2 ANDROID_EXTRA
  additionalCompilerArguments: {}
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def make_project(root: Path) -> Path:
    """Build a small project that exercises every audit rule and every installer anchor."""
    write(root / 'ProjectSettings' / 'ProjectSettings.asset', SETTINGS)
    scripts = root / 'Assets' / 'Scripts'
    write(scripts / 'Assembly-CSharp' / 'Native.cs', """using System.Runtime.InteropServices;
public class Native
{
\t[DllImport("AkSoundEngine")]
\tstatic extern int Init();
#if UNITY_STANDALONE_WIN
\t[DllImport("steam_api64")]
\tstatic extern int Steam();
#endif
\tvoid Dyn() { var t = System.Type.GetType("Foo"); var x = JsonConvert.DeserializeObject<Save>("{}"); }
\tvoid Emit() { var m = new System.Reflection.Emit.DynamicMethod("m", null, null); }
\tvoid Editor() { var s = "UnityEditor.GameView"; }
\tvoid Io() { var p = Path.Combine(Application.streamingAssetsPath, "a.txt"); File.ReadAllText(p); }
\tvoid GuardedIo() { var p = Path.Combine(Application.streamingAssetsPath, "b.txt"); if (!File.Exists(p)) { return; } File.ReadAllText(p); }
}
public struct Save { public int X; }
""")
    write(scripts / 'Assembly-CSharp' / 'Gpu.cs', """public class Gpu
{
\tvoid Run() { if (SystemInfo.supportsComputeShaders) { cs.Dispatch(0, 1, 1, 1); } }
\tvoid Old() { cs.Dispatch(0, 1, 1, 1); }
}
""")
    write(scripts / 'Assembly-CSharp' / 'Editor' / 'Only.cs', 'using UnityEditor;\n')
    write(scripts / 'Rewired_Windows' / 'Rewired_Windows.asmdef', json.dumps({
        'name': 'Rewired_Windows', 'includePlatforms': ['WindowsStandalone64', 'WindowsStandalone32']}))
    write(scripts / 'Rewired_Windows' / 'Win.cs', '[System.Runtime.InteropServices.DllImport("user32.dll")] static extern int X();\n')
    write(scripts / 'IAF.Wwise' / 'Guard.cs', f'#if !({WWISE_NATIVE_GUARD})\nclass Stub {{}}\n#else\nclass Native {{}}\n#endif\n')
    write(scripts / 'IAF.Scripts.Utils' / 'VersioningUtil.cs', VERSIONING_PATCH.old + '\t\treturn text;\n\t}\n')
    write(scripts / 'IAF.Plugins' / 'Rewired' / 'InputManager.cs', REWIRED_PATCH.old + '\t\t\tscriptingAPILevel = ScriptingAPILevel.Net46;\n')
    return root
