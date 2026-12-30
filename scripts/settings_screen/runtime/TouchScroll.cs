using IamFish.Touch;
using UnityEngine;
using UnityEngine.UI;

namespace IamFish.Settings
{
    /// <summary>Moves a settings page with a finger.</summary>
    public static class TouchScroll
    {
        /// <summary>True while the player uses the touch screen: the page then does not follow the selected row.</summary>
        public static bool Moves(Scrollbar bar, float height)
        {
            if (!TouchPad.Active)
            {
                return false;
            }
            if (Input.touchCount == 1 && bar.gameObject.activeSelf && height > 0f)
            {
                Follow(Input.GetTouch(0).deltaPosition, bar, height);
            }
            return true;
        }

        private static void Follow(Vector2 drag, Scrollbar bar, float height)
        {
            // A sideways drag belongs to a slider.
            if (Mathf.Abs(drag.y) <= Mathf.Abs(drag.x))
            {
                return;
            }
            float scale = bar.GetComponentInParent<Canvas>().rootCanvas.scaleFactor;
            bar.value = Mathf.Clamp01(bar.value + drag.y / scale / height);
        }
    }
}
