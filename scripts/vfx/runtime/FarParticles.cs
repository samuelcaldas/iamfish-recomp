using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace IamFish.Effects
{
    /// <summary>
    /// Rests short-lived particles that nobody can see: every car of a level throws dust and pebbles from four wheels, and
    /// each pebble tests the ground, even hundreds of metres away. A resting system keeps playing, so the game may still
    /// start and stop it, but it gets no new particles. "-iamfish-no-rest" leaves all of them on.
    /// </summary>
    internal sealed class FarParticles : MonoBehaviour
    {
        private const string Off = "-iamfish-no-rest";
        private const float Pause = 0.5f;
        private const float Near = 30f;
        private const float Reach = 12f;
        private const float LongestLife = 3f;

        private static readonly HashSet<ParticleSystem> Resting = new HashSet<ParticleSystem>();
        private readonly Plane[] _view = new Plane[6];
        private float _next;

        /// <summary>False wakes everything: used to compare both in one run.</summary>
        public static bool Allowed { get; set; } = true;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void Begin()
        {
            if (!Environment.GetCommandLineArgs().Contains(Off))
            {
                DontDestroyOnLoad(new GameObject("Far particles", typeof(FarParticles)));
            }
        }

        private void Update()
        {
            if (Time.unscaledTime < _next)
            {
                return;
            }
            _next = Time.unscaledTime + Pause;
            Resting.RemoveWhere(system => system == null);
            Camera[] cameras = Camera.allCameras;
            foreach (ParticleSystem system in FindObjectsOfType<ParticleSystem>())
            {
                bool rests = Allowed && MayRest(system) && !cameras.Any(eye => Sees(eye, system.transform.position));
                if (rests != Resting.Contains(system))
                {
                    Change(system, rests);
                }
            }
        }

        private static bool MayRest(ParticleSystem system)
        {
            ParticleSystem.MainModule main = system.main;
            return Resting.Contains(system) || system.emission.enabled && main.loop && !main.prewarm
                && main.simulationSpace == ParticleSystemSimulationSpace.World && main.startLifetime.constantMax <= LongestLife;
        }

        private bool Sees(Camera eye, Vector3 place)
        {
            if ((eye.transform.position - place).sqrMagnitude < Near * Near)
            {
                return true;
            }
            GeometryUtility.CalculateFrustumPlanes(eye, _view);
            return _view.All(side => side.GetDistanceToPoint(place) > -Reach);
        }

        private static void Change(ParticleSystem system, bool rests)
        {
            ParticleSystem.EmissionModule emission = system.emission;
            emission.enabled = !rests;
            if (rests)
            {
                Resting.Add(system);
                system.Clear(false);
                return;
            }
            Resting.Remove(system);
        }
    }
}
