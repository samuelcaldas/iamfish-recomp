using System;
using System.Collections.Generic;
using System.Linq;
using IamFish.Touch;
using Lean.Localization;
using UnityEngine;
using Object = UnityEngine.Object;

namespace IamFish.Settings
{
    /// <summary>The rows of the settings screen on Android and Switch: the original ones that make sense there, and a touch
    /// section made from copies of original rows.</summary>
    public static class HandheldRows
    {
        private const string Argument = "-iamfish-handheld-settings";
        private const string Added = "iamfish.settings.";
        private const string ControllerTitle = "Title (2)";
        private const string ShadowRow = "Shadow Cascade Count";

        // Marked for computers by the game, but useful here.
        private static readonly HashSet<string> Kept = new HashSet<string>
        {
            ControllerTitle, "Texture Quality", "Quality Level", "TargetFrameRate", "Title WindowSettings", "Resolution",
            "Title AdvancedSettings", ShadowRow, "Anti Aliasing"
        };

        public static bool IsHandheld { get; } = Application.platform == RuntimePlatform.Android
            || Environment.GetCommandLineArgs().Contains(Argument);

        /// <summary>Whether a row of a settings page has a use on this device.</summary>
        public static bool Fits(Transform row)
        {
            if (!IsHandheld || Kept.Contains(row.name) || row.name.StartsWith(Added, StringComparison.Ordinal))
            {
                return true;
            }
            var option = row.GetComponent<IGameSettingsOption>();
            if (option != null)
            {
                return option.SupportedPlatforms.HasFlag(Constants.Platforms.Xbox) && row.name != "Monitor";
            }
            return row.GetComponent<PlatformSpecificGameObject>() == null || IsAfterControllerTitle(row);
        }

        private static bool IsAfterControllerTitle(Transform row)
        {
            Transform title = row.parent.Find(ControllerTitle);
            return title == null || row.GetSiblingIndex() > title.GetSiblingIndex();
        }

        /// <summary>Call it when the screen opens, before the first page is chosen.</summary>
        public static void Prepare(CategoryController pages)
        {
            Transform controls = pages.GetPanels[2].transform;
            if (!IsHandheld || controls.Find(Added + "touch") != null)
            {
                return;
            }
            HandheldPhrases.Load();
            Name(pages.GetPanels[1].transform.Find(ShadowRow), "fish.settings.header.ShadowQuality");
            AddTouchSection(pages.GetPanels[0].transform, controls);
        }

        private static void AddTouchSection(Transform options, Transform controls)
        {
            Transform slider = options.Find("Controller Sensitivity");
            int place = controls.Find("Selection").GetSiblingIndex() + 1;
            Copy(controls.Find(ControllerTitle), controls, "touch", place++);
            Copy(slider, controls, "touch.sensitivity", place++).GetComponent<GameSettingsSlider>().Setup(
                TouchSettings.TouchSensitivity, value => TouchSettings.TouchSensitivity = value,
                GameSettingsSlider.LabelFormat.Percentage);
            if (TouchPad.CanTilt)
            {
                Copy(options.Find("Camera Shake"), controls, "tilt", place++).gameObject.AddComponent<TiltRow>();
                Copy(slider, controls, "tilt.sensitivity", place++).GetComponent<GameSettingsSlider>().Setup(
                    TouchSettings.TiltSensitivity, value => TouchSettings.TiltSensitivity = value,
                    GameSettingsSlider.LabelFormat.Percentage);
            }
            Transform space = Object.Instantiate(options.Find("Spacer"), controls);
            space.name = Added + "space";
            space.SetSiblingIndex(place);
        }

        private static Transform Copy(Transform original, Transform page, string name, int place)
        {
            Transform row = Object.Instantiate(original, page);
            row.name = Added + name;
            row.SetSiblingIndex(place);
            Name(row, Added + name);
            return row;
        }

        private static void Name(Transform row, string phrase) =>
            row.GetComponentInChildren<LeanLocalizedTextMeshProUGUI>(true).TranslationName = phrase;
    }

    /// <summary>Shows the tilt setting as it is now, because the button on the screen changes it too.</summary>
    internal sealed class TiltRow : MonoBehaviour
    {
        private void OnEnable() =>
            GetComponent<GameSettingsToggle>().Setup(TouchSettings.TiltOn, value => TouchSettings.TiltOn = value);
    }
}
