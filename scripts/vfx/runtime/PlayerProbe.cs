using System;
using System.Collections;
using System.Linq;
using System.Reflection;
using IAmFish.Core.Bootstrap;
using IAmFish.Fish;
using IAmFish.Player;
using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>
    /// Logs where the player's fish is, what draws it and what the sticks say, every few seconds.
    /// Starts only with its argument. It answers "why can I not see or move the fish" on a device without a debugger.
    /// </summary>
    internal sealed class PlayerProbe : MonoBehaviour
    {
        private const string Argument = "-iamfish-player-probe";
        private const float Interval = 5f;
        private const BindingFlags Hidden = BindingFlags.Instance | BindingFlags.NonPublic;

        private int _frames;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void StartWhenAsked()
        {
            if (!Environment.GetCommandLineArgs().Contains(Argument))
            {
                return;
            }
            DontDestroyOnLoad(new GameObject("Player probe", typeof(PlayerProbe)));
        }

        private void Update() => _frames++;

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
            string.Join(" ", Camera.allCameras.Select(view => $"camera {view.name} at {view.transform.position:F1} mask {view.cullingMask:X}"));
    }
}
