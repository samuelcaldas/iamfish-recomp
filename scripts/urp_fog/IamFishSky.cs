using UnityEngine;
using UnityEngine.Rendering;

namespace IamFish.Rendering
{
    /// <summary>
    /// Keeps one small cubemap of the current sky and derives ambient light and fallback reflections from it.
    /// HDRP rebuilt these on the GPU; the CPU version needs no compute shaders, so it also runs on Switch.
    /// One face is refreshed per frame after a change, except for the first sky of a scene, which is built at once.
    /// </summary>
    public sealed class IamFishSky
    {
        public const int Size = 64;
        private const int Faces = 6;
        private static readonly Vector3[] Forward = { Vector3.right, Vector3.left, Vector3.up, Vector3.down, Vector3.forward, Vector3.back };
        private static readonly Vector3[] Right = { Vector3.back, Vector3.forward, Vector3.right, Vector3.right, Vector3.right, Vector3.left };
        private static readonly Vector3[] Down = { Vector3.down, Vector3.down, Vector3.forward, Vector3.back, Vector3.down, Vector3.down };

        private const int RaysPerFrame = 128;
        private readonly Color[][] pixels = new Color[Faces][];
        private Cubemap cube, reflection;
        private float decodeScale = 1;
        private Look shown, pending;
        private IamFishSkyModel model;
        private Look modelled;
        private int nextFace = Faces, scene = -1;

        public Cubemap Cube { get { return cube; } }
        public bool Ready { get { return cube != null; } }
        /// <summary>Mean radiance of the whole sphere, which is what fog scatters.</summary>
        public Vector4 Ambient { get; private set; }

        /// <summary>Everything the sky depends on, in scene units of ADR 0004.</summary>
        public struct Look
        {
            public int type;
            public Vector3 sun, light, ground, horizon, zenith, aerosol;
            public float anisotropy, gain, diffusion, rotation;
            public Cubemap space;

            public bool SameAir(Look other)
            {
                return Vector3.Dot(sun, other.sun) > 0.99999f && Close(ground, other.ground) && Close(aerosol, other.aerosol)
                    && Mathf.Abs(anisotropy - other.anisotropy) < 0.01f;
            }

            public bool IsNear(Look other)
            {
                return type == other.type && space == other.space && SameAir(other) && Close(light, other.light)
                    && Close(horizon, other.horizon) && Close(zenith, other.zenith) && Mathf.Abs(gain - other.gain) <= 0.01f * other.gain
                    && Mathf.Abs(diffusion - other.diffusion) < 0.01f && Mathf.Abs(rotation - other.rotation) < 0.01f;
            }

            private static bool Close(Vector3 a, Vector3 b) { return (a - b).magnitude <= 0.01f * b.magnitude + 1e-5f; }
        }

        public void Update(Look look, int activeScene, Material material)
        {
            if (cube != null) MatchReflectionDecoding();
            bool first = cube == null || scene != activeScene;
            if (first || (nextFace == Faces && !look.IsNear(shown))) Begin(look);
            if (nextFace == Faces) return;
            if (model != null && !model.Advance(first ? int.MaxValue : RaysPerFrame)) return;
            do FillFace(nextFace++, material); while (first && nextFace < Faces);
            if (nextFace < Faces) return;
            Publish();
            scene = activeScene;
        }

        /// <summary>Also runs while the editor or player shuts down, when touching RenderSettings is a fatal error.</summary>
        public void Release()
        {
            CoreUtils.Destroy(cube);
            CoreUtils.Destroy(reflection);
            cube = reflection = null;
            decodeScale = 1;
        }

        private void Begin(Look look)
        {
            pending = look;
            nextFace = 0;
            if (look.type != 4)
            {
                model = null;
                return;
            }
            if (model != null && look.SameAir(modelled)) return;
            model = new IamFishSkyModel(look.sun, look.ground, look.aerosol, look.anisotropy);
            modelled = look;
        }

        public static Vector3 Direction(int face, int x, int y)
        {
            float u = (x + 0.5f) * 2 / Size - 1, v = (y + 0.5f) * 2 / Size - 1;
            return (Forward[face] + Right[face] * u + Down[face] * v).normalized;
        }

        private void FillFace(int face, Material material)
        {
            if (pending.type == 1)
            {
                pixels[face] = ReadSpace(face, material);
                return;
            }
            var target = pixels[face] ?? (pixels[face] = new Color[Size * Size]);
            for (int y = 0; y < Size; y++)
                for (int x = 0; x < Size; x++)
                {
                    Vector3 value = Radiance(Direction(face, x, y)) * pending.gain;
                    target[y * Size + x] = new Color(value.x, value.y, value.z, 1);
                }
        }

        /// <summary>Shrink one face of the authored cubemap on the GPU, since the asset itself is not readable.</summary>
        private Color[] ReadSpace(int face, Material material)
        {
            material.SetTexture("_SpaceCube", pending.space);
            material.SetFloat("_Rotation", pending.rotation);
            material.SetFloat("_SkyGain", pending.gain);
            material.SetVector("_FaceForward", Forward[face]);
            material.SetVector("_FaceRight", Right[face]);
            material.SetVector("_FaceDown", Down[face]);
            var target = RenderTexture.GetTemporary(Size, Size, 0, RenderTextureFormat.ARGBHalf, RenderTextureReadWrite.Linear);
            var copy = new Texture2D(Size, Size, TextureFormat.RGBAHalf, false, true);
            var previous = RenderTexture.active;
            Graphics.Blit(Texture2D.blackTexture, target, material, 1);
            RenderTexture.active = target;
            copy.ReadPixels(new Rect(0, 0, Size, Size), 0, 0);
            RenderTexture.active = previous;
            RenderTexture.ReleaseTemporary(target);
            var result = copy.GetPixels();
            CoreUtils.Destroy(copy);
            return result;
        }

        private Vector3 Radiance(Vector3 direction)
        {
            if (model != null)
                return Vector3.Scale(Vector3.Scale(model.Radiance(direction), pending.light),
                    IamFishSkyModel.Tint(direction, pending.horizon, pending.zenith));
            // Gradient sky: horizon in the middle, zenith and ground at the ends.
            float height = Mathf.Pow(Mathf.Abs(direction.y), Mathf.Max(0.01f, pending.diffusion));
            return Vector3.Lerp(pending.horizon, direction.y < 0 ? pending.ground : pending.zenith, height);
        }

        private void Publish()
        {
            Upload(ref cube, "IamFishSky", 1);
            shown = pending;
            var ambient = Project();
            Ambient = new Vector4(ambient[0, 0], ambient[1, 0], ambient[2, 0], 1);
            RenderSettings.ambientMode = AmbientMode.Custom;
            RenderSettings.ambientProbe = ambient;
            RenderSettings.ambientIntensity = 1;
            RenderSettings.defaultReflectionMode = DefaultReflectionMode.Custom;
            BindReflection();
            RenderSettings.reflectionIntensity = 1;
            MatchReflectionDecoding();
        }

        private void Upload(ref Cubemap target, string name, float scale)
        {
            if (target == null)
                target = new Cubemap(Size, TextureFormat.RGBAHalf, true) { name = name, hideFlags = HideFlags.HideAndDontSave, filterMode = FilterMode.Trilinear };
            for (int face = 0; face < Faces; face++)
            {
                var colours = pixels[face];
                if (scale != 1) colours = System.Array.ConvertAll(colours, c => new Color(c.r * scale, c.g * scale, c.b * scale, c.a));
                target.SetPixels(colours, (CubemapFace)face);
            }
            target.Apply(true);
        }

        /// <summary>
        /// Mobile targets multiply reflections by a decode factor meant for low range textures. This cubemap is
        /// already in full range, so reflections get a copy divided by that factor. The sky pass reads the original.
        /// </summary>
        private void BindReflection()
        {
            if (decodeScale != 1) Upload(ref reflection, "IamFishSkyReflection", 1 / decodeScale);
            RenderSettings.customReflection = decodeScale == 1 ? cube : reflection;
        }

        private void MatchReflectionDecoding()
        {
            float scale = ReflectionProbe.defaultTextureHDRDecodeValues.x;
            if (scale <= 0 || Mathf.Abs(scale - decodeScale) < 0.001f || nextFace < Faces) return;
            Debug.Log("[IamFishSky] reflection decode scale=" + scale);
            decodeScale = scale;
            BindReflection();
        }

        /// <summary>Project onto Unity's ambient basis, whose value is irradiance divided by pi.</summary>
        private SphericalHarmonicsL2 Project()
        {
            var sums = new Vector3[9];
            float total = 0;
            for (int face = 0; face < Faces; face++)
                for (int index = 0; index < Size * Size; index++)
                {
                    float u = (index % Size + 0.5f) * 2 / Size - 1, v = (index / Size + 0.5f) * 2 / Size - 1;
                    float weight = Mathf.Pow(1 + u * u + v * v, -1.5f);
                    Vector3 d = Direction(face, index % Size, index / Size);
                    Color texel = pixels[face][index];
                    var light = new Vector3(texel.r, texel.g, texel.b) * weight;
                    total += weight;
                    sums[0] += light;
                    sums[1] += light * (2 * d.y);
                    sums[2] += light * (2 * d.z);
                    sums[3] += light * (2 * d.x);
                    sums[4] += light * (3.75f * d.x * d.y);
                    sums[5] += light * (3.75f * d.y * d.z);
                    sums[6] += light * (0.3125f * (3 * d.z * d.z - 1));
                    sums[7] += light * (3.75f * d.x * d.z);
                    sums[8] += light * (0.9375f * (d.x * d.x - d.y * d.y));
                }
            var probe = new SphericalHarmonicsL2();
            for (int channel = 0; channel < 3; channel++)
                for (int band = 0; band < 9; band++) probe[channel, band] = sums[band][channel] / total;
            return probe;
        }
    }
}
