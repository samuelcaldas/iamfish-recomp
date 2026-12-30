using System;
using System.Linq;
using Lean.Localization;
using UnityEngine;
using Object = UnityEngine.Object;

namespace IamFish.Settings
{
    /// <summary>Gives the game the new texts. Its first scene holds a copy of the localization files from when it was made,
    /// so a text that is only in the files is never read.</summary>
    internal static class HandheldPhrases
    {
        private const string Added = "iamfish.settings.";

        public static void Load()
        {
            foreach (LeanLanguageCSV language in Object.FindObjectsOfType<LeanLanguageCSV>())
            {
                if (language.Entries.Any(entry => entry.Name.StartsWith(Added, StringComparison.Ordinal)))
                {
                    continue;
                }
                language.Entries.AddRange(language.Sources.SelectMany(source => Read(source, language.Separator)));
            }
            LeanLocalization.UpdateTranslations();
        }

        private static LeanLanguageCSV.Entry[] Read(TextAsset source, string separator) => source.text
            .Split('\r', '\n')
            .Where(line => line.StartsWith("\"" + Added, StringComparison.Ordinal))
            .Select(line => line.Split(new[] { separator }, 2, StringSplitOptions.None))
            .Select(parts => new LeanLanguageCSV.Entry { Name = parts[0].Trim('"'), Text = parts[1].Trim('"') })
            .ToArray();
    }
}
