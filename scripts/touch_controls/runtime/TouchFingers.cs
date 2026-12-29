using System.Collections.Generic;
using UnityEngine;

namespace IamFish.Touch
{
    /// <summary>Remembers what each finger holds: the stick, the camera or a button. Fed one finger at a time.</summary>
    public sealed class TouchFingers
    {
        private const int Nobody = -1;

        private readonly Dictionary<int, TouchButton> _buttons = new Dictionary<int, TouchButton>();
        private readonly HashSet<TouchButton> _pressed = new HashSet<TouchButton>();
        private int _stickFinger = Nobody;
        private int _cameraFinger = Nobody;
        private Vector2 _cameraPoint;

        public Vector2 Origin { get; private set; }

        public Vector2 Stick { get; private set; }

        /// <summary>Pixels that the camera finger moved in this frame.</summary>
        public Vector2 Drag { get; private set; }

        public bool HoldsStick => _stickFinger != Nobody;

        public bool IsHeld(TouchButton button) => _buttons.ContainsValue(button);

        public bool IsPressed(TouchButton button) => _pressed.Contains(button);

        public void StartFrame()
        {
            _pressed.Clear();
            Drag = Vector2.zero;
        }

        public void Release()
        {
            StartFrame();
            _buttons.Clear();
            _stickFinger = _cameraFinger = Nobody;
            Stick = Vector2.zero;
        }

        public void Land(int finger, Vector2 point, TouchButton button, TouchLayout layout)
        {
            if (button != TouchButton.None)
            {
                _buttons[finger] = button;
                _pressed.Add(button);
                return;
            }
            if (layout.IsStickSide(point) && !HoldsStick)
            {
                _stickFinger = finger;
                Origin = point;
                Stick = Vector2.zero;
                return;
            }
            if (!layout.IsStickSide(point) && _cameraFinger == Nobody)
            {
                _cameraFinger = finger;
                _cameraPoint = point;
            }
        }

        public void Move(int finger, Vector2 point, TouchLayout layout)
        {
            if (finger == _stickFinger)
            {
                Stick = layout.Stick(Origin, point);
            }
            if (finger == _cameraFinger)
            {
                Drag += point - _cameraPoint;
                _cameraPoint = point;
            }
        }

        public void Lift(int finger)
        {
            _buttons.Remove(finger);
            if (finger == _stickFinger)
            {
                _stickFinger = Nobody;
                Stick = Vector2.zero;
            }
            if (finger == _cameraFinger)
            {
                _cameraFinger = Nobody;
            }
        }
    }
}
