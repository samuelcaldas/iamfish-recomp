using System;
using System.Collections.Generic;
using System.Linq;
using IamFish.Touch;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Option = GraphicsService.SettingOption;

namespace IamFish.Settings
{
    /// <summary>The video options of Android and Switch. An option without choices is not shown.</summary>
    public sealed class HandheldGraphicsSettings : IGraphicsSettings
    {
        private const string Prefix = "iamfish.handheld.";
        private const string EarlierFrameRate = Prefix + "earlierFrameRate";

        private static readonly float[] Scales = { 1f, 0.85f, 0.7f, 0.5f };
        private const int DockedScale = 2;
        private static readonly float[] ShadowDistances = { 0f, 15f, 30f, 50f };
        // How early objects change to their simpler versions, and the smallest ones disappear. 1 is the game on a computer.
        private static readonly float[] Details = { 0.3f, 0.5f, 1f };
        // Read once: a phone may slow its display down while the game asks for 30.
        private static readonly int[] Rates = FrameRates.For(Screen.resolutions
            .Select(mode => mode.refreshRate).Append(Screen.currentResolution.refreshRate).Max());
        private static readonly string[] Shadows =
        {
            "fish.ui.settings.button.off", "fish.settings.display.graphics.low", "fish.settings.display.graphics.mid",
            "fish.settings.display.graphics.high"
        };
        private static readonly string[] Qualities =
        {
            "fish.settings.display.graphics.low", "fish.settings.display.graphics.mid", "fish.settings.display.graphics.high"
        };
        private static readonly string[] Switches = { "fish.ui.settings.button.off", "fish.ui.settings.button.on" };
        private static readonly string[] Textures =
        {
            "fish.settings.display.graphics.high", "fish.settings.display.graphics.mid", "fish.settings.display.graphics.low"
        };

        // Used until the player changes the option.
        private static readonly Dictionary<Option, int> Defaults = new Dictionary<Option, int>
        {
            { Option.resolution, 0 },
            { Option.qualityLevel, 1 },
            { Option.shadowsCascadeCount, 3 },
            { Option.textureQuality, 0 },
            { Option.antiAliasing, 0 },
            // An even 30 looks better than a rate that jumps between 30 and 60, and keeps a phone cool.
            { Option.targetFrameRate, FrameRates.Default }
        };

        private static AntialiasingMode _smooth;

        private static UniversalRenderPipelineAsset Pipeline =>
            (UniversalRenderPipelineAsset)GraphicsSettings.currentRenderPipeline;

        /// <summary>The graphics settings for the device on which the game runs.</summary>
        public static IGraphicsSettings Create() => HandheldRows.IsHandheld
            ? (IGraphicsSettings)new HandheldGraphicsSettings()
            : new FallbackGraphicsSettings();

        public void Initialise()
        {
            SetAsideOldFrameRate();
            LoadGraphicsSettings();
            RenderPipelineManager.beginFrameRendering += SmoothEdges;
        }

        public void LoadGraphicsSettings()
        {
            foreach (Option option in Defaults.Keys)
            {
                Apply(option, Value(option));
            }
        }

        public void SaveGraphicsSettings() => PlayerPrefs.Save();

        public void ApplyNonHdrpSettings()
        {
        }

        public void ApplyFrameSettings(HDAdditionalCameraData cameraData)
        {
        }

        /// <summary>The game calls it for each new scene. The Switch may have been docked or taken out since the last one.</summary>
        public void ApplyVolumeSettings(Volume[] sceneVolumes)
        {
            Apply(Option.resolution, Value(Option.resolution));
        }

        public bool IsSettingSupported(Option setting) => Defaults.ContainsKey(setting);

        public void ChangeSetting(Option setting, object value)
        {
            if (!IsSettingSupported(setting))
            {
                return;
            }
            int chosen = Convert.ToInt32(value);
            if (chosen == Value(setting))
            {
                return;
            }
            PlayerPrefs.SetInt(Prefix + setting, chosen);
            PlayerPrefs.Save();
            Apply(setting, chosen);
        }

        public void RestoreDefaultSettings()
        {
            foreach (Option option in Defaults.Keys)
            {
                PlayerPrefs.DeleteKey(Prefix + option);
            }
            PlayerPrefs.Save();
            LoadGraphicsSettings();
        }

        // A new list each time, because the screen writes the translated names into it.
        public string[] GetGraphicOptions(Option setting)
        {
            switch (setting)
            {
                case Option.resolution:
                    return Scales.Select(scale => Mathf.RoundToInt(scale * 100f) + "%").ToArray();
                case Option.shadowsCascadeCount:
                    return Shadows.ToArray();
                case Option.qualityLevel:
                    return Qualities.ToArray();
                case Option.antiAliasing:
                    return Switches.ToArray();
                case Option.textureQuality:
                    return Textures.ToArray();
                case Option.targetFrameRate:
                    return Rates.Select(rate => rate.ToString()).ToArray();
                default:
                    return new string[0];
            }
        }

        public object GetSetting(Option setting)
        {
            switch (setting)
            {
                case Option.ssao:
                case Option.ssr:
                case Option.stopNaN:
                    return false;
                default:
                    return IsSettingSupported(setting) ? Value(setting) : 0;
            }
        }

        /// <summary>What the device uses and the screen shows. A stored rate that this display cannot show stays stored.</summary>
        private static int Value(Option setting)
        {
            int stored = PlayerPrefs.GetInt(Prefix + setting, Default(setting));
            return setting == Option.targetFrameRate ? FrameRates.Nearest(stored, Rates) : stored;
        }

        // A docked Switch draws 1080 lines, too many for its graphics chip.
        private static int Default(Option setting) =>
            setting == Option.resolution && Device.IsConsole && Screen.height > 720 ? DockedScale : Defaults[setting];

        private static void Apply(Option setting, int value)
        {
            switch (setting)
            {
                case Option.resolution:
                    Pipeline.renderScale = At(Scales, value);
                    break;
                case Option.shadowsCascadeCount:
                    Pipeline.shadowDistance = At(ShadowDistances, value);
                    break;
                case Option.qualityLevel:
                    QualitySettings.lodBias = At(Details, value);
                    break;
                case Option.textureQuality:
                    QualitySettings.masterTextureLimit = Mathf.Clamp(value, 0, Textures.Length - 1);
                    break;
                case Option.antiAliasing:
                    _smooth = value != 0 ? AntialiasingMode.FastApproximateAntialiasing : AntialiasingMode.None;
                    break;
                case Option.targetFrameRate:
                    // With vertical sync on, Unity ignores the limit and draws at the speed of the display.
                    QualitySettings.vSyncCount = 0;
                    Application.targetFrameRate = value;
                    break;
            }
            Debug.Log($"[iamfish-settings] {setting}={value}");
        }

        // Once: the earlier screen stored a rate also when the player took a change back, so a stored 60 may be no choice.
        private static void SetAsideOldFrameRate()
        {
            string key = Prefix + Option.targetFrameRate;
            if (PlayerPrefs.HasKey(EarlierFrameRate))
            {
                return;
            }
            int earlier = PlayerPrefs.GetInt(key, 0);
            PlayerPrefs.SetInt(EarlierFrameRate, earlier);
            PlayerPrefs.DeleteKey(key);
            PlayerPrefs.Save();
            Debug.Log($"[iamfish-settings] frame rate of the earlier version set aside: {earlier}");
        }

        // Every frame, because cutscenes and levels bring their own cameras. Only a camera with effects can smooth edges.
        private static void SmoothEdges(ScriptableRenderContext context, Camera[] cameras)
        {
            foreach (Camera camera in cameras)
            {
                if (camera.TryGetComponent(out UniversalAdditionalCameraData data) && data.renderPostProcessing)
                {
                    data.antialiasing = _smooth;
                }
            }
        }

        private static float At(float[] values, int index) => values[Mathf.Clamp(index, 0, values.Length - 1)];
    }
}
