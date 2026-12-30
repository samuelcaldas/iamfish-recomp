using IAmFish.Core.Bootstrap;
using IAmFish.Core.Services;
using UnityEngine;

namespace IamFish.Touch
{
    /// <summary>
    /// Reads the fingers and the accelerometer once for each frame and adds them to the game's input. Shown from the first
    /// touch until a controller is used.
    /// </summary>
    internal sealed class TouchPad : MonoBehaviour
    {
        // Degrees that the camera turns for a drag as long as the screen is high. The game turns 250 a second for a full stick.
        private const float DragDegrees = 130f;
        private const float StickDegreesPerSecond = 250f;

        private readonly TouchFingers _fingers = new TouchFingers();
        private readonly TiltSteering _tilt = new TiltSteering();
        private TouchPicture _picture;
        private TouchLayout _layout;
        private Rect _area;
        private TouchPlace _place;
        private Vector2 _tilted;

        public bool InUse { get; private set; }

        /// <summary>The player is using the touch screen now.</summary>
        public static bool Active { get; private set; }

        public bool JustTouched { get; private set; }

        public static bool CanTilt => SystemInfo.supportsAccelerometer;

        private static bool CanRespawn => Shell.Instance.LevelService != null && !Shell.Instance.LevelService.InTutorial();

        public static TouchPad Create()
        {
            var holder = new GameObject("Touch controls");
            DontDestroyOnLoad(holder);
            return holder.AddComponent<TouchPad>();
        }

        private void Awake()
        {
            // Otherwise a finger is also a mouse, which turns the camera and changes the control mode.
            Input.simulateMouseWithTouches = false;
            Input.multiTouchEnabled = true;
            _picture = new TouchPicture(transform);
        }

        private void OnApplicationFocus(bool focused) => LetGo();

        private void OnApplicationPause(bool paused) => LetGo();

        private void LetGo()
        {
            _fingers.Release();
            _tilt.Recentre();
        }

        /// <summary>Takes this frame's fingers. Call it once for each frame, before AddTo.</summary>
        public void Read(bool controllerUsed, TouchPlace place)
        {
            _fingers.StartFrame();
            JustTouched = false;
            MeasureScreen();
            if (place != _place)
            {
                _place = place;
                LetGo();
            }
            foreach (UnityEngine.Touch touch in Input.touches)
            {
                Take(touch);
            }
            if (controllerUsed && !JustTouched)
            {
                InUse = false;
                LetGo();
            }
            Active = InUse;
            Steer();
            _picture.Show(InUse, _place, _layout, _fingers, CanTilt, TouchSettings.TiltOn, InUse && _place == TouchPlace.Play && CanRespawn);
        }

        private void MeasureScreen()
        {
            if (_layout != null && _area == Screen.safeArea)
            {
                return;
            }
            _area = Screen.safeArea;
            _layout = new TouchLayout(_area, Screen.height);
        }

        private void Take(UnityEngine.Touch touch)
        {
            switch (touch.phase)
            {
                case TouchPhase.Began:
                    Land(touch);
                    break;
                case TouchPhase.Moved:
                case TouchPhase.Stationary:
                    _fingers.Move(touch.fingerId, touch.position, _layout);
                    break;
                case TouchPhase.Ended:
                    // The last piece of a drag arrives with the lift; at few frames per second it is a large one.
                    _fingers.Move(touch.fingerId, touch.position, _layout);
                    _fingers.Lift(touch.fingerId);
                    break;
                default:
                    _fingers.Lift(touch.fingerId);
                    break;
            }
        }

        private void Land(UnityEngine.Touch touch)
        {
            // The first touch only brings the buttons, because the player cannot aim at what is not there yet.
            bool shown = InUse;
            InUse = true;
            JustTouched = true;
            if (!shown || _place == TouchPlace.Menu)
            {
                _tilt.Recentre();
                return;
            }
            TouchButton button = _layout.At(touch.position, _place, CanTilt, CanRespawn);
            if (_place == TouchPlace.Play || button != TouchButton.None)
            {
                _fingers.Land(touch.fingerId, touch.position, button, _layout);
            }
            if (button == TouchButton.Tilt)
            {
                SwitchTilt();
            }
        }

        private void SwitchTilt()
        {
            TouchSettings.TiltOn = !TouchSettings.TiltOn;
            _tilt.Recentre();
            PlayerPrefs.Save();
        }

        private void Steer()
        {
            bool steers = InUse && TouchSettings.TiltOn && CanTilt && _place == TouchPlace.Play;
            _tilted = steers ? _tilt.Read(Input.acceleration, Time.unscaledDeltaTime, TouchSettings.TiltSensitivity) : Vector2.zero;
        }

        /// <summary>The stronger of controller, finger and tilt wins; buttons are added.</summary>
        public void AddTo(ref PlayerInputService.InputStates state)
        {
            if (!InUse || _place == TouchPlace.Menu)
            {
                return;
            }
            Vector2 stick = _fingers.HoldsStick ? _fingers.Stick : _tilted;
            state.LeftStick = Stronger(state.LeftStick, stick);
            state.RightStick = Stronger(state.RightStick, Turn() * TouchSettings.TouchSensitivity);
            state.LeftTrigger = Mathf.Max(state.LeftTrigger, _fingers.IsHeld(TouchButton.Down) ? 1f : 0f);
            state.RightTrigger = Mathf.Max(state.RightTrigger, _fingers.IsHeld(TouchButton.Up) ? 1f : 0f);
            state.ButtonRb |= _fingers.IsPressed(TouchButton.Ability);
            state.ButtonRbHeld |= _fingers.IsHeld(TouchButton.Ability);
            state.ButtonY |= _fingers.IsPressed(TouchButton.Respawn);
            state.ButtonYHeld |= _fingers.IsHeld(TouchButton.Respawn);
            state.ButtonStart |= _fingers.IsPressed(TouchButton.Pause);
        }

        private Vector2 Turn()
        {
            float seconds = Mathf.Max(Time.unscaledDeltaTime, 0.001f);
            return _fingers.Drag / Screen.height * DragDegrees / (StickDegreesPerSecond * seconds);
        }

        private static Vector2 Stronger(Vector2 first, Vector2 second) =>
            first.sqrMagnitude >= second.sqrMagnitude ? first : second;
    }
}
