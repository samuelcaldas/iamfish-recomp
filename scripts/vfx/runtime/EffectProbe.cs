using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>Logs the live particles of each effect every few seconds. Starts only with its argument.</summary>
    internal sealed class EffectProbe : MonoBehaviour
    {
        private const string Argument = "-iamfish-effect-probe";
        private const float Interval = 5f;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void StartWhenAsked()
        {
            if (!Environment.GetCommandLineArgs().Contains(Argument))
            {
                return;
            }
            DontDestroyOnLoad(new GameObject("Effect probe", typeof(EffectProbe)));
        }

        private IEnumerator Start()
        {
            var pause = new WaitForSecondsRealtime(Interval);
            while (true)
            {
                yield return pause;
                Debug.Log("[iamfish-effects] " + Summary());
            }
        }

        private static string Summary()
        {
            IEnumerable<string> lines = FindObjectsOfType<ParticleFallback>()
                .GroupBy(fallback => fallback.Effect)
                .Select(group => $"{group.Key}: {group.Sum(fallback => fallback.AliveCount)} in {group.Count()}");
            return string.Join("; ", lines);
        }
    }
}
