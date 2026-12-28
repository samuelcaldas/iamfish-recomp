"""Compile the C# sky model that runs in the game and compare it with the Python one checked against the probes.

compare_sky.py proves the Python model against the original game; this proves that IamFishSkyModel.cs is that model,
that its lookup table is close to the marched values, and how long one sky takes. Unity is not needed: a few
UnityEngine types are replaced by stand-ins in a temporary console project.

Args:    --output FILE
Env:     none
Output:  generated/sky-model-check.json; exit status 1 when a limit is exceeded
Needs:   dotnet SDK and numpy (in .venv)
Example: .venv/bin/python scripts/urp_diagnostics/check_sky_model.py
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/urp_diagnostics'))
import compare_sky  # noqa: E402

MODEL = ROOT / 'scripts/urp_fog/IamFishSkyModel.cs'
CASES = {'noon': ((0.23, 0.92, 0.32), 0.0), 'low': ((0.9, 0.19, -0.38), 0.0), 'dusty': ((0.22, 0.92, -0.33), -0.652)}
GROUND, DUST = (0.0929, 0.0809, 0.1038), 0.9
EXACT_LIMIT, TABLE_LIMIT = 0.03, 0.06
PROJECT = '''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework>
<LangVersion>8.0</LangVersion><InvariantGlobalization>true</InvariantGlobalization></PropertyGroup></Project>'''
STANDINS = '''
namespace UnityEngine {
public struct Vector3 { public float x, y, z; public Vector3(float a, float b, float c) { x = a; y = b; z = c; }
 public float this[int i] { get { return i == 0 ? x : i == 1 ? y : z; } }
 public static Vector3 zero { get { return new Vector3(); } }
 public Vector3 normalized { get { float n = (float)System.Math.Sqrt(Dot(this, this)); return new Vector3(x / n, y / n, z / n); } }
 public static float Dot(Vector3 a, Vector3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
 public static Vector3 operator +(Vector3 a, Vector3 b) { return new Vector3(a.x + b.x, a.y + b.y, a.z + b.z); }
 public static Vector3 Lerp(Vector3 a, Vector3 b, float t) { t = Mathf.Clamp01(t); return new Vector3(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t); } }
public static class Mathf { public const float PI = 3.14159274f;
 public static float Sqrt(float v) { return (float)System.Math.Sqrt(v); } public static float Acos(float v) { return (float)System.Math.Acos(v); }
 public static float Asin(float v) { return (float)System.Math.Asin(v); } public static float Clamp01(float v) { return Clamp(v, 0, 1); }
 public static float Clamp(float v, float a, float b) { return System.Math.Max(a, System.Math.Min(b, v)); } public static int Min(int a, int b) { return System.Math.Min(a, b); } } }
'''
PROGRAM = '''
using System; using System.Globalization; using System.IO; using UnityEngine; using IamFish.Rendering;
static class Program {
 static Vector3 Read(string line) { var p = line.Split(' '); return new Vector3(F(p[0]), F(p[1]), F(p[2])); }
 static float F(string s) { return float.Parse(s, CultureInfo.InvariantCulture); }
 static string Text(Vector3 v) { return v.x.ToString("R") + " " + v.y.ToString("R") + " " + v.z.ToString("R"); }
 static void Main(string[] args) {
  var lines = File.ReadAllLines(args[0]); IamFishSkyModel model = null;
  for (int round = 0; round < 3; round++) {
   var clock = System.Diagnostics.Stopwatch.StartNew();
   model = new IamFishSkyModel(Read(lines[0]), Read(lines[1]), Read(lines[2]), F(lines[3]));
   while (!model.Advance(64)) { }
   if (round == 2) Console.WriteLine(clock.Elapsed.TotalMilliseconds);
  }
  Console.WriteLine(Text(IamFishSkyModel.SunTransmittance(Read(lines[0]).normalized.y)));
  for (int i = 4; i < lines.Length; i++) Console.WriteLine(Text(model.Exact(Read(lines[i]))) + " " + Text(model.Radiance(Read(lines[i]))));
 } }
'''


def relative_error(got, wanted):
    """95th percentile, with a floor so that near-black texels do not dominate."""
    return float(np.percentile(np.abs(got - wanted) / (wanted + 0.02 * wanted.max()), 95))


def check(folder, sun, anisotropy):
    sun = np.array(sun) / np.linalg.norm(sun)
    directions = compare_sky.face_directions(12)
    lines = [sun, GROUND, (DUST,) * 3, (anisotropy,), *directions]
    (folder / 'input.txt').write_text('\n'.join(' '.join(f'{x:.8g}' for x in line) for line in lines))
    output = subprocess.run(['dotnet', str(folder / 'out/sky.dll'), str(folder / 'input.txt')], capture_output=True, text=True, check=True).stdout.split('\n')
    values = np.array([[float(x) for x in line.split()] for line in output[2:] if line])
    ground = np.array(GROUND)
    wanted = compare_sky.sky(directions, sun, ground, anisotropy, compare_sky.multiple_scattering(sun, ground))[0]
    light = compare_sky.sunlight(np.zeros(1), sun[1:2])[0]
    sunny = np.array([float(x) for x in output[1].split()])
    return {'milliseconds': round(float(output[0]), 1), 'exact_error': relative_error(values[:, :3], wanted),
            'table_error': relative_error(values[:, 3:], values[:, :3]),
            'sun_error': float(np.abs(sunny - light).max()), 'sun_transmittance': np.round(light, 3).tolist()}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--output', type=Path, default=ROOT / 'generated/sky-model-check.json')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        for name, text in {'sky.csproj': PROJECT, 'Standins.cs': STANDINS, 'Program.cs': PROGRAM, 'Model.cs': MODEL.read_text()}.items():
            (folder / name).write_text(text)
        built = subprocess.run(['dotnet', 'build', '-c', 'Release', '-o', str(folder / 'out'), str(folder / 'sky.csproj')], capture_output=True, text=True)
        if built.returncode:
            sys.exit(built.stdout)
        report = {name: check(folder, *case) for name, case in CASES.items()}
    args.output.write_text(json.dumps(report, indent=1))
    for name, row in report.items():
        print(name, row)
    print(args.output)
    good = all(row['exact_error'] < EXACT_LIMIT and row['table_error'] < TABLE_LIMIT and row['sun_error'] < 0.01 for row in report.values())
    return 0 if good else 1


if __name__ == '__main__':
    raise SystemExit(main())
