// Checks of the touch controls without Unity's native part. Run by tests/test_touch_controls.py.
using System;
using IamFish.Touch;
using UnityEngine;

internal static class Checks
{
    private static int _failures;

    private static void Check(bool passed, string text)
    {
        if (!passed)
        {
            Console.WriteLine("FAIL " + text);
            _failures++;
        }
    }

    private static bool Near(float first, float second) => Math.Abs(first - second) < 0.02f;

    private static int Main()
    {
        foreach (var size in new[] { new Vector2(1280, 720), new Vector2(1920, 1080), new Vector2(2340, 1080) })
        {
            Layout(new Rect(80, 0, size.x - 160, size.y), size.y);
        }
        Fingers();
        Tilt();
        Console.WriteLine(_failures == 0 ? "all passed" : _failures + " failed");
        return _failures;
    }

    private static void Layout(Rect area, float height)
    {
        var layout = new TouchLayout(area, height);
        foreach (TouchButton button in TouchLayout.Buttons)
        {
            Vector2 centre = layout.Centre(button, TouchPlace.Play);
            float radius = layout.Radius(button);
            Check(centre.x - radius >= area.xMin && centre.x + radius <= area.xMax && centre.y - radius >= area.yMin
                && centre.y + radius <= area.yMax, button + " is inside the safe area");
            Check(layout.At(centre, TouchPlace.Play, true, true) == button, button + " answers at its centre");
            foreach (TouchButton other in TouchLayout.Buttons)
            {
                Check(other == button || (centre - layout.Centre(other, TouchPlace.Play)).magnitude > radius + layout.Radius(other),
                    button + " does not cover " + other);
            }
        }
        Check(layout.At(layout.Centre(TouchButton.Up, TouchPlace.Play), TouchPlace.Film, true, true) == TouchButton.None, "a film has no swim button");
        Check(layout.At(layout.Centre(TouchButton.Pause, TouchPlace.Play), TouchPlace.Film, true, true) == TouchButton.Pause, "a film can pause");
        Vector2 corner = layout.Centre(TouchButton.Pause, TouchPlace.Map);
        Check(corner.x < area.center.x && layout.At(corner, TouchPlace.Map, true, true) == TouchButton.Pause, "the map can pause, away from the score");
        Check(layout.At(layout.Centre(TouchButton.Respawn, TouchPlace.Play), TouchPlace.Play, true, false) == TouchButton.None, "no respawn in the tutorial");
        Check(!TouchLayout.IsShown(TouchButton.Tilt, TouchPlace.Play, false, true), "no tilt button without a sensor");
    }

    private static void Fingers()
    {
        var layout = new TouchLayout(new Rect(0, 0, 1280, 720), 720);
        var fingers = new TouchFingers();
        fingers.StartFrame();
        fingers.Land(0, new Vector2(200, 200), TouchButton.None, layout);
        fingers.Land(1, new Vector2(900, 400), TouchButton.None, layout);
        fingers.Land(2, layout.Centre(TouchButton.Up, TouchPlace.Play), TouchButton.Up, layout);
        fingers.Land(3, new Vector2(300, 300), TouchButton.None, layout);
        Check(fingers.IsPressed(TouchButton.Up) && fingers.IsHeld(TouchButton.Up), "a button is pressed when the finger lands");
        fingers.StartFrame();
        fingers.Move(0, new Vector2(200, 200 + layout.StickRadius / 2), layout);
        fingers.Move(1, new Vector2(930, 400), layout);
        fingers.Move(3, new Vector2(0, 0), layout);
        Check(!fingers.IsPressed(TouchButton.Up) && fingers.IsHeld(TouchButton.Up), "a held button is pressed only once");
        Check(Near(fingers.Stick.y, 0.5f) && Near(fingers.Stick.x, 0f), "the first finger on the left is the stick");
        Check(Near(fingers.Drag.x, 30f), "the finger on the right turns the camera");
        fingers.StartFrame();
        Check(fingers.Drag == Vector2.zero, "a still finger does not turn the camera");
        fingers.Move(0, new Vector2(1200, 200), layout);
        Check(Near(fingers.Stick.x, 1f), "the stick stops at its edge and keeps its finger on the other half");
        fingers.Lift(0);
        fingers.Lift(2);
        Check(!fingers.HoldsStick && fingers.Stick == Vector2.zero && !fingers.IsHeld(TouchButton.Up), "lifting lets go");
        fingers.Land(4, new Vector2(100, 100), TouchButton.None, layout);
        fingers.Release();
        Check(!fingers.HoldsStick, "leaving the game lets go");
    }

    private static Vector3 Held(float pitch, float roll)
    {
        float up = pitch * Mathf.Deg2Rad;
        float side = roll * Mathf.Deg2Rad;
        return new Vector3(Mathf.Sin(side), -Mathf.Sin(up) * Mathf.Cos(side), -Mathf.Cos(up) * Mathf.Cos(side));
    }

    private static void Tilt()
    {
        foreach (float hold in new[] { 0f, 45f, 80f })
        {
            var tilt = new TiltSteering();
            Check(tilt.Read(Held(hold, 0), 1f) == Vector2.zero, "the first position is neutral at " + hold);
            Check(tilt.Read(Held(hold + 3, 3), 1f).magnitude < 0.01f, "small movements do nothing at " + hold);
            Vector2 right = tilt.Read(Held(hold, 40), 1f);
            Check(right.x > 0.95f && Math.Abs(right.y) < 0.1f, "right edge down steers right at " + hold + ": " + right);
            Check(tilt.Read(Held(hold, -15), 1f).x < -0.3f, "left edge down steers left at " + hold);
            Check(tilt.Read(Held(hold - 30, 0), 1f).y > 0.95f, "top edge away steers forward at " + hold);
            Check(tilt.Read(Held(hold + 30, 0), 1f).y < -0.95f, "top edge near steers back at " + hold);
            tilt.Recentre();
            Check(tilt.Read(Held(hold + 30, 0), 1f) == Vector2.zero, "a new neutral position at " + hold);
        }
        Check(new TiltSteering().Read(Vector3.zero, 1f) == Vector2.zero, "no sensor, no steering");
        float weak = Tilted(0f);
        float normal = Tilted(1f);
        float strong = Tilted(2f);
        Check(weak > 0f && weak < normal && normal < strong, $"sensitivity: {weak} {normal} {strong}");
        Check(Mathf.Abs(strong - 1f) < 0.01f, "the highest sensitivity reaches a full stick early");
    }

    private static float Tilted(float sensitivity)
    {
        var tilt = new TiltSteering();
        tilt.Read(Held(45, 0), 1f, sensitivity);
        return tilt.Read(Held(45, 13), 1f, sensitivity).x;
    }
}
