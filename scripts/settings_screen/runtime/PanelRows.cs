using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.UI;

namespace IamFish.Settings
{
    /// <summary>Links the rows of a settings page that are visible, once the page decided what it shows.</summary>
    public static class PanelRows
    {
        public static List<Selectable> Connect(Transform page)
        {
            List<Selectable> rows = page.Cast<Transform>()
                .Where(row => row.gameObject.activeSelf)
                .Select(row => row.GetComponent<IGameSettingsOption>()?.Selectable)
                .Where(row => row != null)
                .ToList();
            for (int i = 0; i < rows.Count; i++)
            {
                rows[i].navigation = new Navigation
                {
                    mode = Navigation.Mode.Explicit,
                    selectOnUp = i > 0 ? rows[i - 1] : null,
                    selectOnDown = i < rows.Count - 1 ? rows[i + 1] : null
                };
            }
            Measure(page);
            return rows;
        }

        // The scroll component reads the height of the page only when it is enabled.
        private static void Measure(Transform page)
        {
            LayoutRebuilder.ForceRebuildLayoutImmediate((RectTransform)page);
            var scroll = page.GetComponent<PanelScroll>();
            if (scroll == null)
            {
                return;
            }
            scroll.enabled = false;
            scroll.enabled = true;
        }
    }
}
