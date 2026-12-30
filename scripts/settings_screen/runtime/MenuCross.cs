using IAmFish.Core.Bootstrap;
using IAmFish.Core.Services;
using UnityEngine;
using UnityEngine.EventSystems;

namespace IamFish.Settings
{
    /// <summary>The cross of the controller moves the selection in menus. The game itself moves it only with the stick.</summary>
    internal sealed class MenuCross : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void StartOnHandheld()
        {
            if (HandheldRows.IsHandheld)
            {
                DontDestroyOnLoad(new GameObject("Menu cross", typeof(MenuCross)));
            }
        }

        private void LateUpdate()
        {
            EventSystem events = EventSystem.current;
            GameObject selected = events == null ? null : events.currentSelectedGameObject;
            if (selected == null || !selected.activeInHierarchy || Shell.Instance?.InputService == null)
            {
                return;
            }
            MoveDirection direction = Pressed(Shell.Instance.InputService.InputState);
            if (direction == MoveDirection.None || IsValueChange(direction, selected))
            {
                return;
            }
            var move = new AxisEventData(events) { moveDir = direction, moveVector = Vector(direction) };
            ExecuteEvents.Execute(selected, move, ExecuteEvents.moveHandler);
        }

        private static MoveDirection Pressed(PlayerInputService.InputStates state) =>
            state.DpadUp ? MoveDirection.Up
            : state.DpadDown ? MoveDirection.Down
            : state.DpadLeft ? MoveDirection.Left
            : state.DpadRight ? MoveDirection.Right
            : MoveDirection.None;

        // The rows of the settings screen already change their value with the cross.
        private static bool IsValueChange(MoveDirection direction, GameObject selected) =>
            (direction == MoveDirection.Left || direction == MoveDirection.Right)
            && selected.GetComponentInParent<IGameSettingsOption>() != null;

        private static Vector2 Vector(MoveDirection direction)
        {
            switch (direction)
            {
                case MoveDirection.Up: return Vector2.up;
                case MoveDirection.Down: return Vector2.down;
                case MoveDirection.Left: return Vector2.left;
                default: return Vector2.right;
            }
        }
    }
}
