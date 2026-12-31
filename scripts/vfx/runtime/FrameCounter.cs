using System;
using System.Globalization;
using System.Linq;
using System.Text;
using UnityEngine;
using UnityEngine.Profiling;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace IamFish.Effects
{
    /// <summary>Frames counted over a stretch of time, and the slowest of them.</summary>
    internal struct FrameTally
    {
        private int _frames;

        public float Seconds { get; private set; }
        public float Slowest { get; private set; }
        public float Rate => Seconds > 0f ? _frames / Seconds : 0f;

        public void Add(float seconds)
        {
            _frames++;
            Seconds += seconds;
            Slowest = Mathf.Max(Slowest, seconds);
        }
    }

    /// <summary>Writes the numbers of a stretch of time, for the screen or for one log line.</summary>
    internal sealed class FrameText
    {
        private const long Megabyte = 1024 * 1024;
        private readonly StringBuilder _line = new StringBuilder(160);
        private readonly FrameTiming[] _timings = new FrameTiming[1];

        public string Write(FrameTally recent, FrameTally level, string separator)
        {
            _line.Clear();
            _line.AppendFormat(CultureInfo.InvariantCulture, "{0:F1} frames/s{1}average {2:F1}{1}slowest {3:F1} ms",
                recent.Rate, separator, level.Rate, recent.Slowest * 1000f);
            AppendMemory(separator);
            AppendGraphicsTime(separator);
            return _line.ToString();
        }

        private void AppendMemory(string separator)
        {
            _line.AppendFormat(CultureInfo.InvariantCulture, "{0}memory {1} of {2} MB", separator,
                Profiler.GetTotalAllocatedMemoryLong() / Megabyte, Profiler.GetTotalReservedMemoryLong() / Megabyte);
        }

        /// <summary>Left out where the system gives no time, as OpenGL ES often does.</summary>
        private void AppendGraphicsTime(string separator)
        {
            if (FrameTimingManager.GetLatestTimings(1, _timings) == 0 || _timings[0].gpuFrameTime <= 0)
            {
                return;
            }
            _line.AppendFormat(CultureInfo.InvariantCulture, "{0}graphics {1:F1} ms", separator, _timings[0].gpuFrameTime);
        }
    }

    /// <summary>
    /// Shows the frame rate in the upper left corner and logs it, in debug builds only.
    /// An argument turns it off; nothing turns it on in a release build.
    /// </summary>
    internal sealed class FrameCounter : MonoBehaviour
    {
        private const string Argument = "-iamfish-no-frame-counter";
        private const float ScreenInterval = 0.5f;
        private const float LogInterval = 5f;
        // The first frames after a load or a pause last as long as the wait.
        private const int SettlingFrames = 2;

        private readonly FrameText _text = new FrameText();
        private FrameTally _shown, _logged, _level;
        private int _settling = SettlingFrames;
        private Text _label;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void StartInDebugBuild()
        {
            if (!Debug.isDebugBuild || Environment.GetCommandLineArgs().Contains(Argument))
            {
                return;
            }
            DontDestroyOnLoad(new GameObject("Frame counter", typeof(FrameCounter)));
        }

        private void Awake()
        {
            _label = FrameLabel.Create(transform);
            SceneManager.sceneLoaded += RestartAverage;
        }

        private void OnDestroy() => SceneManager.sceneLoaded -= RestartAverage;

        private void RestartAverage(Scene scene, LoadSceneMode mode)
        {
            _level = default;
            _settling = SettlingFrames;
        }

        private void OnApplicationPause(bool paused) => _settling = SettlingFrames;

        private void OnApplicationFocus(bool focused) => _settling = SettlingFrames;

        private void Update()
        {
            FrameTimingManager.CaptureFrameTimings();
            if (_settling > 0)
            {
                _settling--;
                return;
            }
            Count(Time.unscaledDeltaTime);
        }

        private void Count(float seconds)
        {
            _shown.Add(seconds);
            _logged.Add(seconds);
            _level.Add(seconds);
            Show();
            Log();
        }

        private void Show()
        {
            if (_shown.Seconds < ScreenInterval)
            {
                return;
            }
            _label.text = _text.Write(_shown, _level, "\n");
            _shown = default;
        }

        private void Log()
        {
            if (_logged.Seconds < LogInterval)
            {
                return;
            }
            Debug.Log("[iamfish-frames] " + _text.Write(_logged, _level, ", "));
            _logged = default;
        }
    }

    /// <summary>One outlined text on its own canvas, above every canvas of the game. It takes no touches.</summary>
    internal static class FrameLabel
    {
        private const float Margin = 8f;
        private const int FontSize = 18;

        public static Text Create(Transform owner)
        {
            AddCanvas(owner.gameObject);
            var label = new GameObject("Numbers", typeof(Text), typeof(Outline)).GetComponent<Text>();
            label.transform.SetParent(owner, false);
            Place(label.rectTransform);
            Style(label);
            return label;
        }

        private static void AddCanvas(GameObject owner)
        {
            var canvas = owner.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            canvas.sortingOrder = short.MaxValue;
            var scaler = owner.AddComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1280f, 720f);
            scaler.matchWidthOrHeight = 1f;
        }

        /// <summary>Upper left corner of the safe area, so that a phone's camera hole does not cover it.</summary>
        private static void Place(RectTransform rect)
        {
            Rect safe = Screen.safeArea;
            var corner = new Vector2(safe.xMin / Screen.width, safe.yMax / Screen.height);
            rect.pivot = new Vector2(0f, 1f);
            rect.anchorMin = rect.anchorMax = corner;
            rect.anchoredPosition = new Vector2(Margin, -Margin);
        }

        private static void Style(Text label)
        {
            label.font = Resources.GetBuiltinResource<Font>("Arial.ttf");
            label.fontSize = FontSize;
            label.color = Color.white;
            label.raycastTarget = false;
            label.horizontalOverflow = HorizontalWrapMode.Overflow;
            label.verticalOverflow = VerticalWrapMode.Overflow;
            label.GetComponent<Outline>().effectColor = Color.black;
        }
    }
}
