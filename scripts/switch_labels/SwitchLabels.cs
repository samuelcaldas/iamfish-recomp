using System;
using System.Collections.Generic;
using System.Linq;
using Lean.Localization;
using TMPro;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace IamFish.Switch
{
    /// <summary>
    /// Shows the button names of a Nintendo Switch controller in place of those of an Xbox controller.
    /// Runs only on that console, or with its argument, so the Linux and Android editions keep the original labels.
    /// </summary>
    internal static class SwitchLabels
    {
        private const string Argument = "-iamfish-switch-labels";
        private const string Console = "Nintendo";
        private const string Folder = "SwitchLabels/";

        private static readonly Dictionary<string, string> Pictures = new Dictionary<string, string>
        {
            { "lt", "button_zl" },
            { "rt", "button_zr" },
            { "lb", "button_l" },
            { "rb", "button_r" },
            { "button_view", "button_minus" },
            { "controller_xbox", "pad" },
        };

        private static readonly Dictionary<string, string> Words = new Dictionary<string, string>
        {
            { "LT", "ZL" },
            { "RT", "ZR" },
            { "LB", "L" },
            { "RB", "R" },
        };

        private static readonly Dictionary<string, string> Phrases = new Dictionary<string, string>
        {
            { "fish.settings.controls.button.lt", "ZL" },
            { "fish.settings.controls.button.rt", "ZR" },
            { "fish.settings.controls.button.lb", "L" },
            { "fish.settings.controls.button.rb", "R" },
            { "fish.settings.controls.button.menu", "+" },
            { "fish.settings.controls.button.view", "-" },
        };

        /// <summary>Before the first scene, so that this runs ahead of every label that listens to the language.</summary>
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        private static void StartOnConsole()
        {
            if (!SystemInfo.deviceModel.StartsWith(Console, StringComparison.Ordinal)
                && !Environment.GetCommandLineArgs().Contains(Argument))
            {
                return;
            }
            LeanLocalization.OnLocalizationChanged += TranslatePhrases;
            SceneManager.sceneLoaded += (scene, mode) => Relabel(scene.name);
        }

        private static void TranslatePhrases()
        {
            foreach (KeyValuePair<string, string> phrase in Phrases)
            {
                LeanTranslation translation = LeanLocalization.GetTranslation(phrase.Key);
                if (translation != null)
                {
                    translation.Data = phrase.Value;
                }
            }
        }

        /// <summary>Loaded prefabs are changed too, so panels created later already have the right labels.</summary>
        private static void Relabel(string scene)
        {
            int pictures = Resources.FindObjectsOfTypeAll<Image>().Count(ChangePicture);
            int words = Resources.FindObjectsOfTypeAll<TMP_Text>().Count(ChangeWord);
            Debug.Log($"[iamfish-labels] {scene}: {pictures} pictures, {words} words");
        }

        private static bool ChangePicture(Image image)
        {
            if (image.sprite == null || !Pictures.TryGetValue(image.sprite.name, out string name))
            {
                return false;
            }
            var picture = Resources.Load<Sprite>(Folder + name);
            if (picture == null)
            {
                throw new InvalidOperationException($"the build has no picture {Folder}{name}");
            }
            image.sprite = picture;
            return true;
        }

        private static bool ChangeWord(TMP_Text label)
        {
            if (label.text == null || !Words.TryGetValue(label.text, out string word))
            {
                return false;
            }
            label.text = word;
            return true;
        }
    }
}
