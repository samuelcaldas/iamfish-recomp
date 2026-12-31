#!/usr/bin/env python3
"""Compile every generated and handwritten URP shader for Vulkan and GLES3.

Uses a scratch Unity project with only the URP package, so a run takes about a
minute instead of a full player build. The game project is only read.

Args:    --license-file PATH   Unity .ulf (default: ~/.local/share/unity3d/Unity/Unity_lic.ulf)
         --timeout SECONDS     Editor limit (default: 1200)
Inputs:  installed Unity 2020.3.9f1 and the managed storage root (scripts/iamfish_storage.py)
Output:  generated/shader-compile-report.json, generated/logs/shader_compile.log; exit 1 on any error
Example: python3 scripts/check_urp_shaders.py
"""
import argparse
import collections
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import iamfish_storage as storage
import install_precise_depth
import install_smooth_edges
from urp_conversion import SHADERS, SOURCE, shader_source

REPO = Path(__file__).resolve().parents[1]
LOGS = REPO / 'generated/logs'
REPORT = REPO / 'generated/shader-compile-report.json'
PACKAGE = 'com.unity.render-pipelines.universal'
MODULES = ('terrain', 'physics', 'particlesystem', 'animation', 'ui', 'vr', 'xr', 'imgui', 'jsonserialize', 'terrainphysics')

LOG_MESSAGE = re.compile(r"(?m)^Shader (error|warning) in '([^']+)': (.*?)(?: at line (\d+))?(?: \(on (\w+)\))?$")


def prepare(project):
    """Rewrite the scratch project inputs, keeping its import cache."""
    editor = project / 'Assets/Editor'
    shaders = project / 'Assets/Shader'
    for path in (editor, shaders, project / 'Packages', project / 'ProjectSettings', LOGS):
        path.mkdir(parents=True, exist_ok=True)
    # The embedded core package brings its tests, and they compile only with the test framework.
    dependencies = {PACKAGE: '10.5.0', 'com.unity.test-framework': '1.1.24',
                    **{f'com.unity.modules.{name}': '1.0.0' for name in MODULES}}
    (project / 'Packages/manifest.json').write_text(json.dumps({'dependencies': dependencies}))
    (project / 'ProjectSettings/ProjectVersion.txt').write_text('m_EditorVersion: 2020.3.9f1\n')
    install_precise_depth.install(project)
    install_smooth_edges.CHANGE.install(project)
    shutil.copy(REPO / 'scripts/urp_diagnostics/ShaderCompileGate.cs', editor)
    sources = {f'IamFish{name}.shader': shader_source(name) for name in SHADERS}
    sources.update({path.name: path.read_text() for path in (SOURCE.parent / 'urp_fog').glob('*.shader')})
    sources.update({f'IamFish{path.name}': path.read_text() for path in (SOURCE.parent / 'vfx/shaders').glob('*.shader')})
    # The gate compiles only shaders of the project, so the changed one of the package goes in as a copy.
    final = project / 'Packages' / install_smooth_edges.CHANGE.name / install_smooth_edges.SHADER.target
    sources['IamFishFinalPost.shader'] = final.read_text().replace('"Hidden/Universal Render Pipeline/FinalPost"', '"IamFish/FinalPost"')
    for name, text in sources.items():
        (shaders / name).write_text(every_variant(text))
    (project / 'Assets/result.tsv').unlink(missing_ok=True)
    return sorted(sources)


def every_variant(text):
    """Without materials Unity strips each shader_feature, so compile them as multi_compile here."""
    return text.replace('#pragma shader_feature', '#pragma multi_compile')


def log_messages(log):
    """Read compiler messages from the editor log: the message API drops some of them after a bundle build."""
    found = LOG_MESSAGE.findall(log)
    return [(severity.capitalize(), shader, platform, line, text) for severity, shader, text, line, platform in found]


def summarize(rows, expected):
    """Split messages by severity and report shaders the editor never compiled."""
    issues, compiled = collections.defaultdict(set), collections.Counter()
    for severity, path, where, line, text in rows:
        name = Path(path).name
        if severity == 'ok':
            compiled[name] += 1
            continue
        issues[severity.lower()].add((name, where if severity == 'Error' else '', line, text))
    missing = [name for name in expected if not compiled[name]]
    return {'compiled_variants': dict(sorted(compiled.items())), 'missing': missing,
            'errors': sorted(issues['error']), 'warnings': sorted(issues['warning'])}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--license-file', type=Path, default=Path.home() / '.local/share/unity3d/Unity/Unity_lic.ulf')
    parser.add_argument('--timeout', type=int, default=1200)
    args = parser.parse_args()
    if not args.license_file.is_file():
        parser.error(f'missing Unity license: {args.license_file}')
    project = storage.check(storage.FAST / 'cache/shader-check')
    expected = prepare(project)
    log = LOGS / 'shader_compile.log'
    command = storage.local_prefix(project, project, LOGS, args.license_file, temp='shader-check') + [
        '/opt/unity/Editor/Unity', '-batchmode', '-nographics', '-quit', '-projectPath', '/work/unity_project',
        '-executeMethod', 'ShaderCompileGate.Run', '-logFile', '/src/generated/logs/shader_compile.log']
    status = subprocess.run(command, timeout=args.timeout, check=False).returncode
    result = project / 'Assets/result.tsv'
    if not result.is_file():
        print(f'FAILED: editor exit {status} without a result; see {log}')
        return 1
    report = summarize([line.split('\t') for line in result.read_text().splitlines()] + log_messages(log.read_text(errors='replace')), expected)
    REPORT.write_text(json.dumps(report, indent=2) + '\n')
    failed = bool(status or report['errors'] or report['missing'])
    print(f"{'FAILED' if failed else 'PASSED'}: {len(expected)} shaders, {len(report['errors'])} errors, "
          f"{len(report['warnings'])} warnings, missing {report['missing']}; report: {REPORT}")
    for issue in report['errors'][:20]:
        print('  ', *issue)
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
