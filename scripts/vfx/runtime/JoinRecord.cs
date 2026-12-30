using UnityEngine;
using UnityEngine.Rendering;

namespace IamFish.Effects
{
    /// <summary>
    /// Holds the single objects beside the joined ones, only in a package built to compare them
    /// (build_unity_android.py --compare-joined). Written by scripts/merging/IamFishJoinStillObjects.cs.
    /// </summary>
    public sealed class JoinRecord : MonoBehaviour
    {
        public Renderer[] Singles;
        public ShadowCastingMode[] SingleShadows;
        public Renderer[] Replacements;
        public Renderer[] Joined;

        /// <summary>Shows the single objects instead of the joined ones, or back.</summary>
        public void ShowSingles(bool singles)
        {
            for (int index = 0; index < Singles.Length; index++)
            {
                if (Replacements[index] != null)
                {
                    Singles[index].enabled = singles && Replacements[index].enabled;
                }
                Singles[index].shadowCastingMode = singles ? SingleShadows[index] : ShadowCastingMode.Off;
            }
            foreach (Renderer part in Joined)
            {
                part.forceRenderingOff = singles;
            }
        }
    }
}
