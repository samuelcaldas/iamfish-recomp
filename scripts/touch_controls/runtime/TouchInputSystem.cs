using IAmFish.Core.Bootstrap;
using IAmFish.Core.Services;
using IAmFish.Input;
using Rewired;
using UnityEngine;

namespace IamFish.Touch
{
    /// <summary>
    /// The game's input with the touch screen and tilt beside it. The game reads one state for each frame, so what the
    /// fingers do is merged into it and every controller works as before. Installed by install_touch_controls.py.
    /// </summary>
    public sealed class TouchInputSystem : IInputSystem
    {
        private const float PadUse = 0.3f;
        private const string LoadingScreen = "DefaultLoadingScreen";

        private readonly IInputSystem _controllers;
        private readonly TouchPad _pad;

        public TouchInputSystem(IInputSystem controllers)
        {
            _controllers = controllers;
            _pad = TouchPad.Create();
            IgnoreMouseOfTouchScreen();
        }

        /// <summary>Android reports a finger as a mouse too, whatever Unity is told, and the mouse turns the camera.</summary>
        private static void IgnoreMouseOfTouchScreen()
        {
            if (Application.platform == RuntimePlatform.Android && UnityEngine.Input.touchSupported)
            {
                ReInput.controllers.Mouse.enabled = false;
            }
        }

        public float MouseSensitivity
        {
            get => _controllers.MouseSensitivity;
            set => _controllers.MouseSensitivity = value;
        }

        public float ControllerSensitivity
        {
            get => _controllers.ControllerSensitivity;
            set => _controllers.ControllerSensitivity = value;
        }

        // Without a controller the game shows the keys of a keyboard, which a player with a touch screen does not have.
        public bool ControllerActive => _pad.InUse || _controllers.ControllerActive;

        public bool IsJoystickConnected() => _controllers.IsJoystickConnected();

        // The game starts as if a keyboard was in use, and the first press of a controller is then lost to the change.
        public ControllerGeneralization GetLastUsedController() =>
            _pad.InUse || Device.IsConsole ? ControllerGeneralization.Xbox : _controllers.GetLastUsedController();

        public void UpdateInput(out PlayerInputService.InputStates[] inputState)
        {
            _controllers.UpdateInput(out inputState);
            _pad.Read(IsUsed(inputState[0]), CurrentPlace());
            _pad.AddTo(ref inputState[0]);
        }

        public string FindKeyForAction(string action, ControllerInputType controller, InputType inputType) =>
            _controllers.FindKeyForAction(action, controller, inputType);

        public bool AnyKeyPressed() => _pad.JustTouched || _controllers.AnyKeyPressed();

        public IInputSystemRemapHandler InitiateKeyboardMouseRebindFor(string action, InputType type, float timeout) =>
            _controllers.InitiateKeyboardMouseRebindFor(action, type, timeout);

        public void RestoreDefaultKeybindingsForKeyboardAndMouse() =>
            _controllers.RestoreDefaultKeybindingsForKeyboardAndMouse();

        private static bool IsUsed(PlayerInputService.InputStates state) =>
            state.LeftStick.magnitude > PadUse || state.RightStick.magnitude > PadUse || state.LeftTrigger > PadUse
            || state.RightTrigger > PadUse || state.ButtonAHeld || state.ButtonBHeld || state.ButtonXHeld || state.ButtonYHeld
            || state.ButtonLbHeld || state.ButtonRbHeld || state.ButtonStart || state.ButtonBack
            || state.DpadUp || state.DpadDown || state.DpadLeft || state.DpadRight;

        /// <summary>Menus are touched directly, so the pad belongs to play, and a film and the map have only the pause button.</summary>
        private static TouchPlace CurrentPlace()
        {
            Shell shell = Shell.Instance;
            if (shell == null || shell.UIService == null || !shell.UIService.IsServiceReady()
                || shell.UIService.PanelManager.IsAnyPanelShowing()
                || UnityEngine.SceneManagement.SceneManager.GetSceneByName(LoadingScreen).isLoaded)
            {
                return TouchPlace.Menu;
            }
            if (shell.CutSceneService != null && shell.CutSceneService.Playing)
            {
                return TouchPlace.Film;
            }
            if (shell.SceneManager.CurrentSceneType == Constants.SceneType.Map)
            {
                return TouchPlace.Map;
            }
            return shell.LevelService != null && shell.LevelService.HasFishManager && !shell.LevelService.IsLevelCompleted
                ? TouchPlace.Play : TouchPlace.Menu;
        }
    }
}
