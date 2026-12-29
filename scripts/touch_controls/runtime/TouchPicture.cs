using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace IamFish.Touch
{
    /// <summary>Draws the stick and the buttons. They take no part in the game's interface, so menus work as before.</summary>
    internal sealed class TouchPicture
    {
        private const int Order = 30000;
        private const float Knob = 0.45f;
        private const float SymbolSize = 1.1f;
        private static readonly Color Idle = new Color(1f, 1f, 1f, 0.35f);
        private static readonly Color Held = new Color(1f, 1f, 1f, 0.75f);
        private static readonly Color Symbol = new Color(0.05f, 0.15f, 0.2f, 0.9f);
        private static readonly Color SymbolOff = new Color(0.05f, 0.15f, 0.2f, 0.3f);

        private readonly Canvas _canvas;
        private readonly Dictionary<TouchButton, Image> _buttons = new Dictionary<TouchButton, Image>();
        private readonly Dictionary<TouchButton, Image> _symbols = new Dictionary<TouchButton, Image>();
        private readonly Image _stick;
        private readonly Image _knob;

        public TouchPicture(Transform holder)
        {
            _canvas = holder.gameObject.AddComponent<Canvas>();
            _canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            _canvas.sortingOrder = Order;
            Sprite disc = TouchSymbols.Disc();
            _stick = Add(disc, Idle);
            _knob = Add(disc, Held);
            foreach (TouchButton button in TouchLayout.Buttons)
            {
                _buttons[button] = Add(disc, Idle);
                _symbols[button] = Add(TouchSymbols.For(button), Symbol);
            }
            _canvas.enabled = false;
        }

        private Image Add(Sprite sprite, Color colour)
        {
            var part = new GameObject(sprite.name, typeof(RectTransform));
            part.transform.SetParent(_canvas.transform, false);
            var image = part.AddComponent<Image>();
            image.sprite = sprite;
            image.color = colour;
            image.raycastTarget = false;
            image.rectTransform.anchorMin = image.rectTransform.anchorMax = Vector2.zero;
            return image;
        }

        public void Show(bool inUse, TouchPlace place, TouchLayout layout, TouchFingers fingers, bool canTilt, bool tiltOn,
                         bool canRespawn)
        {
            _canvas.enabled = inUse && place != TouchPlace.Menu;
            if (!_canvas.enabled)
            {
                return;
            }
            foreach (TouchButton button in TouchLayout.Buttons)
            {
                bool shown = TouchLayout.IsShown(button, place, canTilt, canRespawn);
                Put(_buttons[button], shown, layout.Centre(button, place), layout.Radius(button), fingers.IsHeld(button) ? Held : Idle);
                Put(_symbols[button], shown, layout.Centre(button, place), layout.Radius(button) * SymbolSize / 2f,
                    button == TouchButton.Tilt && !tiltOn ? SymbolOff : Symbol);
            }
            Put(_stick, fingers.HoldsStick, fingers.Origin, layout.StickRadius, Idle);
            Put(_knob, fingers.HoldsStick, fingers.Origin + fingers.Stick * layout.StickRadius, layout.StickRadius * Knob, Held);
        }

        private static void Put(Image image, bool shown, Vector2 centre, float radius, Color colour)
        {
            image.enabled = shown;
            image.rectTransform.anchoredPosition = centre;
            image.rectTransform.sizeDelta = Vector2.one * (2f * radius);
            image.color = colour;
        }
    }
}
