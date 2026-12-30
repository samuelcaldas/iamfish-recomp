using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using UnityEngine.LowLevel;

namespace IamFish.Effects
{
    /// <summary>
    /// Times each step of Unity's frame on the main thread. An optimised player has no markers for them, so this puts a
    /// clock reading between the steps. The physics steps repeat inside a slow frame; their number is counted too.
    /// </summary>
    internal sealed class FrameClock
    {
        private sealed class Step
        {
            public string Name;
            public long Ticks;
            public int Runs;
        }

        private readonly List<Step> _steps = new List<Step>();
        private long _last;

        /// <summary>Puts the clock into the frame. Call once.</summary>
        public void Install()
        {
            PlayerLoopSystem frame = PlayerLoop.GetCurrentPlayerLoop();
            for (int index = 0; index < frame.subSystemList.Length; index++)
            {
                PlayerLoopSystem phase = frame.subSystemList[index];
                if (phase.subSystemList != null)
                {
                    phase.subSystemList = WithReadings(phase).ToArray();
                    frame.subSystemList[index] = phase;
                }
            }
            PlayerLoop.SetPlayerLoop(frame);
        }

        private IEnumerable<PlayerLoopSystem> WithReadings(PlayerLoopSystem phase)
        {
            yield return Reading(() => _last = Stopwatch.GetTimestamp());
            foreach (PlayerLoopSystem part in phase.subSystemList)
            {
                var step = new Step { Name = phase.type.Name + "." + part.type.Name };
                _steps.Add(step);
                yield return part;
                yield return Reading(() => Add(step));
            }
        }

        private static PlayerLoopSystem Reading(PlayerLoopSystem.UpdateFunction read) =>
            new PlayerLoopSystem { type = typeof(FrameClock), updateDelegate = read };

        private void Add(Step step)
        {
            long now = Stopwatch.GetTimestamp();
            step.Ticks += now - _last;
            step.Runs++;
            _last = now;
        }

        public void Clear()
        {
            foreach (Step step in _steps)
            {
                step.Ticks = 0;
                step.Runs = 0;
            }
        }

        /// <summary>Milliseconds per frame of the most expensive steps, and how often physics ran in a frame.</summary>
        public string Report(int frames)
        {
            double unit = 1000.0 / Stopwatch.Frequency / Math.Max(1, frames);
            string phases = string.Join(", ", _steps.GroupBy(step => step.Name.Split('.')[0])
                .Select(phase => $"{phase.Key} {Number(phase.Sum(step => step.Ticks) * unit)}"));
            string steps = string.Join(", ", _steps.OrderByDescending(step => step.Ticks).Take(16)
                .Select(step => $"{step.Name} {Number(step.Ticks * unit)}"));
            int physics = _steps.Where(step => step.Name.StartsWith("FixedUpdate.", StringComparison.Ordinal)).Select(step => step.Runs).DefaultIfEmpty().Max();
            return $"{phases}; physics steps per frame {Number((double)physics / Math.Max(1, frames))}; {steps}";
        }

        private static string Number(double value) => value.ToString("F1", CultureInfo.InvariantCulture);
    }
}
