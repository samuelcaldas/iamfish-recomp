using System;
using System.Collections;
using System.Linq;
using System.Reflection;
using IAmFish.Core.Bootstrap;
using IAmFish.Core.Services;
using IAmFish.Fish;
using IAmFish.Player;
using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>
    /// Logs where the player's fish is, what draws it and what the sticks say, every few seconds.
    /// Also logs every change of the input that the game itself receives, as "[iamfish-input]".
    /// Starts only with its argument. It answers "why can I not see or move the fish" on a device without a debugger.
    /// </summary>
    internal sealed class PlayerProbe : MonoBehaviour
    {
        private const string Argument = "-iamfish-player-probe";
        private const float Interval = 5f;
        private const BindingFlags Hidden = BindingFlags.Instance | BindingFlags.NonPublic;

        private int _frames;
        private string _pressed = "";

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void StartWhenAsked()
        {
            if (!Environment.GetCommandLineArgs().Contains(Argument))
            {
                return;
            }
            DontDestroyOnLoad(new GameObject("Player probe", typeof(PlayerProbe)));
        }

        private void Update()
        {
            _frames++;
            string pressed = Pressed();
            if (pressed != _pressed)
            {
                Debug.Log($"[iamfish-input] {(pressed.Length == 0 ? "nothing" : pressed)}");
                _pressed = pressed;
            }
        }

        private static string Pressed()
        {
            if (Shell.Instance == null || Shell.Instance.InputService == null)
            {
                return "";
            }
            PlayerInputService.InputStates input = Shell.Instance.InputService.InputState;
            var parts = new (string Name, bool On)[]
            {
                ("A", input.ButtonAHeld), ("B", input.ButtonBHeld), ("X", input.ButtonXHeld), ("Y", input.ButtonYHeld),
                ("L", input.ButtonLbHeld), ("R", input.ButtonRbHeld),
                ("ZL", input.LeftTrigger > 0.5f), ("ZR", input.RightTrigger > 0.5f),
                ("plus", input.ButtonStart), ("minus", input.ButtonBack),
                ("up", input.DpadUp), ("down", input.DpadDown), ("left", input.DpadLeft), ("right", input.DpadRight),
                ("left stick " + Direction(input.LeftStick), Direction(input.LeftStick).Length > 0),
                ("right stick " + Direction(input.RightStick), Direction(input.RightStick).Length > 0)
            };
            return string.Join(", ", parts.Where(part => part.On).Select(part => part.Name));
        }

        private static string Direction(Vector2 stick)
        {
            string vertical = stick.y > 0.3f ? "up" : stick.y < -0.3f ? "down" : "";
            string horizontal = stick.x > 0.3f ? "right" : stick.x < -0.3f ? "left" : "";
            return (vertical + " " + horizontal).Trim();
        }

        private IEnumerator Start()
        {
            var pause = new WaitForSecondsRealtime(Interval);
            while (true)
            {
                yield return pause;
                Debug.Log($"[iamfish-player] {_frames / Interval:F1} frames/s, time scale {Time.timeScale:F2}; {Fish()}; {Sticks()}; {View()}");
                _frames = 0;
            }
        }

        private static string Fish()
        {
            if (Shell.Instance == null || Shell.Instance.LevelService == null || !Shell.Instance.LevelService.HasFishManager)
            {
                return "no level";
            }
            FishController fish = Shell.Instance.LevelService.CurrentFish;
            if (fish == null)
            {
                return "no fish";
            }
            Rigidbody body = fish.RootRigidbody;
            return $"fish {fish.name} active {fish.gameObject.activeInHierarchy} at {fish.transform.position:F2} body {body.position:F2} "
                + $"speed {body.velocity.magnitude:F2} kinematic {body.isKinematic} water {fish.InWater} control {fish.IsControlAllowed}, "
                + string.Join(", ", fish.GetComponentsInChildren<Renderer>(true).Take(6).Select(Describe));
        }

        private static string Describe(Renderer part) =>
            $"[{part.name} on {part.enabled && part.gameObject.activeInHierarchy} seen {part.isVisible} layer {part.gameObject.layer} "
            + $"at {part.bounds.center:F2} size {part.bounds.size.magnitude:F2} {(part.sharedMaterial == null ? "no material" : part.sharedMaterial.shader.name)}]";

        private static string Sticks()
        {
            var control = FindObjectOfType<UserControlFish>();
            return control == null ? "no control" : $"left {Read(control, "_leftStick")} right {Read(control, "_rightStick")} disabled {Read(control, "_controlsDisabled")}";
        }

        private static object Read(UserControlFish control, string name)
        {
            for (Type type = control.GetType(); type != null; type = type.BaseType)
            {
                FieldInfo field = type.GetField(name, Hidden);
                if (field != null) return field.GetValue(control);
            }
            return "?";
        }

        private static string View() =>
            string.Join(" ", Camera.allCameras.Select(view => $"camera {view.name} at {view.transform.position:F1} turned {view.transform.eulerAngles:F0} mask {view.cullingMask:X}"));
    }
}
