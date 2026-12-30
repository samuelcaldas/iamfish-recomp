"""Run the bowl-water surface without compute shaders.

AssetRipper cannot recover compute kernels, so WaterSurfaceCompute.compute holds empty functions and the
water height texture stayed at zero. The wave simulation itself already runs as C# jobs; the GPU only copied
its result and derived normals. This patch does both on the CPU, which also suits GLES3 and Switch
(half floats, because GLES3 does not promise filtering of full float textures).
The simulation runs at each physics step, up to three times in a slow frame, but only the last result is seen. The
textures are therefore sent once per frame, when the renderer asks for them, and only while the water is in view: on the
Switch each of these small uploads takes 1.3 ms (docs/specs/switch-performance/spec.md).
Import only: used by scripts/migrate_hdrp_to_urp.py and, on every build, by scripts/build_unity_android.py.
"""
import re

SIMULATION = 'Scripts/Assembly-CSharp/VehicularWaterSim.cs'
MARKER = '// iamfish cpu water surface v1'
ACCESSORS = '''	public Texture SpringTex => _heightTexture;

	public Texture NormTex => _normalTexture;
'''
ONCE_MARKER = '// iamfish water upload once per frame v1'
ONCE_ACCESSORS = f'''	{ONCE_MARKER}
	private bool _surfaceChanged;

	public Texture SpringTex
	{{
		get
		{{
			ShowSurface();
			return _heightTexture;
		}}
	}}

	public Texture NormTex
	{{
		get
		{{
			ShowSurface();
			return _normalTexture;
		}}
	}}

	private void ShowSurface()
	{{
		Renderer water = _vehicularWaterArbitrary.FluidVolumeRenderer;
		if (_surfaceChanged && water != null && water.isVisible)
		{{
			UploadSurface();
		}}
	}}
'''
FIELDS = f'''	{MARKER}
	private Texture2D _heightTexture;

	private Texture2D _normalTexture;

	private ushort[] _heightTexels;

	private ushort[] _normalTexels;

	private float[] _heights;

{ACCESSORS}'''
UPLOAD = '''
	private void UploadSurface()
	{
		_surfaceChanged = false;
		int size = SpringRes;
		if (_heightTexture == null || _heightTexture.width != size)
		{
			ReleaseSurface();
			_heightTexture = CreateSurface(TextureFormat.RHalf, size, "spring" + _instanceId);
			_normalTexture = CreateSurface(TextureFormat.RGBAHalf, size, "normal" + _instanceId);
			_heights = new float[size * size];
			_heightTexels = new ushort[size * size];
			_normalTexels = new ushort[4 * size * size];
		}
		// Springs are stored column by column, textures row by row.
		for (int x = 0; x < size; x++)
		{
			for (int y = 0; y < size; y++)
			{
				float height = Mathf.Clamp01(SpringPositionsNativeArray[x * size + y]);
				_heights[y * size + x] = height;
				_heightTexels[y * size + x] = Mathf.FloatToHalf(height);
			}
		}
		// Original NormKernel: the two triangles around each sample, "offset" apart in the unit square.
		float offset = Mathf.Max(0.001f, _vehicularWaterArbitrary.RecalculatedNormalSampleOffset);
		float scale = _vehicularWaterArbitrary.NormalHeightScale;
		for (int y = 0; y < size; y++)
		{
			for (int x = 0; x < size; x++)
			{
				float u = (x + 0.5f) / size;
				float v = (y + 0.5f) / size;
				float slopeX = (Height(u - offset, v) - Height(u + offset, v)) * scale;
				float slopeZ = (Height(u, v - offset) - Height(u, v + offset)) * scale;
				Vector3 normal = new Vector3(slopeX, 2f * offset, slopeZ).normalized;
				int texel = 4 * (y * size + x);
				_normalTexels[texel] = Mathf.FloatToHalf(normal.x);
				_normalTexels[texel + 1] = Mathf.FloatToHalf(normal.y);
				_normalTexels[texel + 2] = Mathf.FloatToHalf(normal.z);
				_normalTexels[texel + 3] = Mathf.FloatToHalf(1f);
			}
		}
		_heightTexture.SetPixelData(_heightTexels, 0);
		_heightTexture.Apply(false);
		_normalTexture.SetPixelData(_normalTexels, 0);
		_normalTexture.Apply(false);
	}

	private float Height(float u, float v)
	{
		int size = SpringRes;
		float x = Mathf.Clamp(u * size - 0.5f, 0f, size - 1);
		float y = Mathf.Clamp(v * size - 0.5f, 0f, size - 1);
		int left = (int)x;
		int low = (int)y;
		int right = Mathf.Min(left + 1, size - 1);
		int high = Mathf.Min(low + 1, size - 1);
		float bottom = Mathf.Lerp(_heights[low * size + left], _heights[low * size + right], x - left);
		float top = Mathf.Lerp(_heights[high * size + left], _heights[high * size + right], x - left);
		return Mathf.Lerp(bottom, top, y - low);
	}

	private static Texture2D CreateSurface(TextureFormat format, int size, string name)
	{
		return new Texture2D(size, size, format, false, true) { name = name, wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear };
	}

	private void ReleaseSurface()
	{
		UnityEngine.Rendering.CoreUtils.Destroy(_heightTexture);
		UnityEngine.Rendering.CoreUtils.Destroy(_normalTexture);
		_heightTexture = null;
		_normalTexture = null;
	}
'''


def method_span(text, signature):
    """Start and end of a method body, braces included."""
    start = text.index('{', text.index(signature))
    depth = 0
    for index in range(start, len(text)):
        depth += {'{': 1, '}': -1}.get(text[index], 0)
        if depth == 0:
            return start, index + 1
    raise ValueError(f'Unclosed method: {signature}')


def replace_body(text, signature, body):
    start, end = method_span(text, signature)
    return text[:start] + '{\n' + body + '\t}' + text[end:]


def edit_body(text, signature, pattern, replacement):
    start, end = method_span(text, signature)
    body, count = re.subn(pattern, lambda _: replacement, text[start:end], flags=re.S)
    if count != 1:
        raise ValueError(f'{signature}: expected one match, found {count}')
    return text[:start] + body + text[end:]


def once_per_frame(text):
    """Send the surface when it is drawn, not at each physics step."""
    if ONCE_MARKER in text:
        return text
    if text.count(ACCESSORS) != 1:
        raise ValueError('VehicularWaterSim: texture accessors of the CPU surface not found')
    text = text.replace(ACCESSORS, ONCE_ACCESSORS)
    if '_surfaceChanged = false;' not in text:
        text = edit_body(text, 'private void UploadSurface()', r'^\{\n', '{\n\t\t_surfaceChanged = false;\n')
    return edit_body(text, 'public void DispatchJob()', r'\t\tUploadSurface\(\);\n', '\t\t_surfaceChanged = true;\n')


def cpu_surface(text):
    """Return the simulation source with GPU copies replaced. Raises when the source is not the known one."""
    if MARKER in text:
        return once_per_frame(text)
    text, count = re.subn(r'\tpublic RenderTexture SpringTex => _springTex;\n\n\tpublic RenderTexture NormTex => _normTex;\n',
                          lambda _: FIELDS, text)
    if count != 1:
        raise ValueError('VehicularWaterSim: texture accessors not found')
    text = re.sub(r'\tprivate RenderTexture _(?:springTex|springOutTex|normTex);\n\n', '', text)
    text = replace_body(text, 'public void DispatchCompute()', '\t\tDispatchJob();\n')
    text = edit_body(text, 'public void DispatchJob()', r'\t\tif \(!_cs\)\n\t\t\{.*?\n\t\t\}\n', '')
    text = edit_body(text, 'public void DispatchJob()', r'\t\t_springPositionsBuffer\.SetData.*?(?=\t\}$)', '\t\tUploadSurface();\n')
    text = replace_body(text, 'public void SwapSimulationProcess(', '\t\t// Both modes share the job arrays now.\n')
    text = edit_body(text, 'public void ChangeSimResolution(', r'\t\t_springOutTex = [^\n]*\n\t\t_springTex = [^\n]*\n', '')
    text = edit_body(text, 'public void ChangeSimResolution(', r'\t\tResetComputeBuffers\(len\);\n', '\t\tUploadSurface();\n')
    text = edit_body(text, 'public void Reset()', r'\t\t_springOutTex = .*?(?=\t\}$)', '\t\tUploadSurface();\n')
    text = re.sub(r'\tprivate void ResetComputeBuffers\(int len\)\n\t\{.*?\n\t\}\n\n', '', text, flags=re.S)
    text = edit_body(text, 'public void Dispose()', r'\t\tif \(_springPositionsBuffer != null\).*?_spring1DVelocityBuffer\.Dispose\(\);\n\t\t\}\n',
                     '\t\tReleaseSurface();\n')
    text = re.sub(r'\tprivate ComputeBuffer _\w+;\n\n', '', text)
    start, _ = method_span(text, 'private RenderTexture CreateTexture(')
    start = text.rindex('\n', 0, text.rindex('private RenderTexture', 0, start))
    _, end = method_span(text, 'private RenderTexture CreateTexture(')
    return once_per_frame(text[:start] + UPLOAD + text[end:].lstrip('\n'))


def install(assets, changes):
    path = assets / SIMULATION
    if not path.is_file():
        changes.pending.append(f'{SIMULATION}: missing')
        return
    changes.write(path, cpu_surface(path.read_text(encoding='utf-8')))


def install_for_build(project):
    """Bring the simulation of a migrated project up to date. Raises ValueError or OSError when it is not the known one."""
    path = project / 'Assets' / SIMULATION
    before = path.read_text(encoding='utf-8')
    after = cpu_surface(before)
    if after != before:
        path.write_text(after, encoding='utf-8')
