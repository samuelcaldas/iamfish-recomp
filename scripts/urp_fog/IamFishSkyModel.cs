using System;
using UnityEngine;

namespace IamFish.Rendering
{
    /// <summary>
    /// Radiance of HDRP's physically based sky for one sun of unit illuminance, computed on the CPU.
    /// Single scattering in a spherical atmosphere plus Hillaire's isotropic multiple scattering.
    /// The unit radiance only depends on elevation and on the angle to the sun, so it is marched once into a small
    /// table; light, tints and gain are applied on lookup and never cause a new march.
    /// scripts/urp_diagnostics/compare_sky.py holds the same model and checks it against the original probes.
    /// </summary>
    public sealed class IamFishSkyModel
    {
        private const double Radius = 6378100, Top = 8000 / 0.144765;
        private const double AirHeight = 8000, AerosolHeight = 1200, Aerosol = 1e-5;
        private const double LowestCosine = -0.2;
        private const int Steps = 24, SunSteps = 12, Levels = 32, Cosines = 64, Bounces = 12, BounceRays = 64;
        private static readonly double[] Air = { 5.8e-6, 1.35e-5, 3.31e-5 };
        private static readonly double[] AirAlbedo = { 0.9, 0.9, 1 };
        private static double[] sunTable;

        private readonly Vector3 sun, ground, aerosolTint;
        private readonly double anisotropy;
        private const int Above = 32, Below = 10, Azimuths = 24, Rays = (Above + Below) * Azimuths;
        private const double Dip = 0.002;
        private readonly double[] bounces = new double[Bounces * 3];
        private readonly double[] light = new double[3], through = new double[3], result = new double[3], keep = new double[3];
        private readonly Vector3[] table = new Vector3[Rays];
        private bool isotropic, bounced;
        private int nextRay;

        public IamFishSkyModel(Vector3 sun, Vector3 ground, Vector3 aerosolTint, float anisotropy)
        {
            this.sun = sun.normalized;
            this.ground = ground;
            this.aerosolTint = aerosolTint;
            this.anisotropy = anisotropy;
            if (sunTable == null) sunTable = BuildSunTable();
            BuildBounces();
        }

        /// <summary>March some more rays of the table. Returns true when it is complete.</summary>
        public bool Advance(int rays)
        {
            for (; rays > 0 && nextRay < Rays; rays--, nextRay++)
                table[nextRay] = Exact(TableDirection(nextRay / Azimuths, nextRay % Azimuths));
            return nextRay == Rays;
        }

        /// <summary>Radiance seen from near sea level along a unit direction, marched without the table.</summary>
        public Vector3 Exact(Vector3 direction)
        {
            return March(direction, 10, out _);
        }

        /// <summary>Radiance seen from near sea level along a unit direction, from the completed table.</summary>
        public Vector3 Radiance(Vector3 direction)
        {
            float side = Mathf.Sqrt(direction.x * direction.x + direction.z * direction.z);
            float flat = Mathf.Sqrt(sun.x * sun.x + sun.z * sun.z);
            float facing = side * flat < 1e-6f ? 1 : (direction.x * sun.x + direction.z * sun.z) / (side * flat);
            float column = Mathf.Acos(Mathf.Clamp(facing, -1, 1)) / Mathf.PI * (Azimuths - 1);
            bool up = direction.y >= -(float)Dip / 2;
            int first = up ? 0 : Above, last = (up ? Above : Above + Below) - 2;
            float height = up ? direction.y : (float)((-direction.y - Dip) / (1 - Dip));
            float row = first + Mathf.Sqrt(Mathf.Clamp01(height)) * ((up ? Above : Below) - 1);
            int y = Mathf.Min((int)row, last), x = Mathf.Min((int)column, Azimuths - 2), at = y * Azimuths + x;
            Vector3 near = Vector3.Lerp(table[at], table[at + 1], column - x);
            return Vector3.Lerp(near, Vector3.Lerp(table[at + Azimuths], table[at + Azimuths + 1], column - x), row - y);
        }

        /// <summary>Sunlight left at sea level after crossing the atmosphere. HDRP applied this to lit surfaces too.</summary>
        public static Vector3 SunTransmittance(float cosine)
        {
            if (sunTable == null) sunTable = BuildSunTable();
            var left = new double[3];
            Sunlight(0, cosine, left);
            return new Vector3((float)left[0], (float)left[1], (float)left[2]);
        }

        private Vector3 TableDirection(int row, int column)
        {
            bool up = row < Above;
            double part = up ? row / (Above - 1.0) : (row - Above) / (Below - 1.0);
            double y = up ? part * part : -(Dip + (1 - Dip) * part * part);
            double angle = Math.Atan2(sun.z, sun.x) + Math.PI * column / (Azimuths - 1), side = Math.Sqrt(Math.Max(0, 1 - y * y));
            return new Vector3((float)(side * Math.Cos(angle)), (float)y, (float)(side * Math.Sin(angle)));
        }

        /// <summary>HDRP blends the authored tints by elevation, without converting them from gamma.</summary>
        public static Vector3 Tint(Vector3 direction, Vector3 horizon, Vector3 zenith)
        {
            return Vector3.Lerp(horizon, zenith, Mathf.Asin(Mathf.Clamp01(direction.y)) / (Mathf.PI / 2));
        }

        private Vector3 March(Vector3 direction, double height, out Vector3 kept)
        {
            double cosine = direction.y, from = Radius + height, b = from * cosine;
            double floor = b * b + Radius * Radius - from * from;
            bool below = cosine < 0 && floor > 0;
            double length = below ? -b - Math.Sqrt(floor) : Exit(height, cosine);
            double facing = Vector3.Dot(direction, sun), rayleigh, mie;
            Phases(facing, out rayleigh, out mie);
            for (int c = 0; c < 3; c++)
            {
                through[c] = 1;
                result[c] = keep[c] = 0;
            }
            for (int step = 0; step < Steps; step++)
            {
                double near = Square((double)step / Steps), far = Square((step + 1.0) / Steps);
                double distance = length * (near + far) / 2, width = length * (far - near);
                double level = Math.Max(0, Along(height, cosine, distance));
                Sunlight(level, (from * sun.y + distance * facing) / (Radius + level), light);
                double air = Math.Exp(-level / AirHeight), aerosol = Math.Exp(-level / AerosolHeight) * Aerosol;
                for (int c = 0; c < 3; c++)
                {
                    double gas = air * Air[c] * AirAlbedo[c], dust = aerosol * aerosolTint[c];
                    double extinction = air * Air[c] + aerosol, passed = Math.Exp(-extinction * width);
                    double weight = through[c] * (1 - passed) / extinction;
                    result[c] += weight * (light[c] * (gas * rayleigh + dust * mie) + (gas + dust) * Bounce(level, c));
                    keep[c] += weight * (gas + dust);
                    through[c] *= passed;
                }
            }
            if (below)
            {
                double spot = Math.Max(0, Math.Min(1, (from * sun.y + length * facing) / Radius));
                Sunlight(0, spot, light);
                for (int c = 0; c < 3; c++) result[c] += through[c] * ground[c] / Math.PI * spot * light[c];
            }
            kept = new Vector3((float)keep[0], (float)keep[1], (float)keep[2]);
            return new Vector3((float)result[0], (float)result[1], (float)result[2]);
        }

        private void Phases(double facing, out double rayleigh, out double mie)
        {
            rayleigh = mie = 1 / (4 * Math.PI);
            if (isotropic) return;
            double g = anisotropy;
            rayleigh = 3 / (16 * Math.PI) * (1 + facing * facing);
            mie = 3 / (8 * Math.PI) * (1 - g * g) / (2 + g * g) * (1 + facing * facing) / Math.Pow(1 + g * g - 2 * g * facing, 1.5);
        }

        private void BuildBounces()
        {
            isotropic = true;
            var values = new double[Bounces * 3];
            for (int row = 0; row < Bounces; row++)
            {
                Vector3 total = Vector3.zero, kept = Vector3.zero;
                double level = Square(row / (Bounces - 1.0)) * Top;
                for (int ray = 0; ray < BounceRays; ray++)
                {
                    total += March(Spiral(ray), level + 1, out Vector3 part);
                    kept += part;
                }
                for (int c = 0; c < 3; c++)
                    values[row * 3 + c] = total[c] / BounceRays / (1 - Math.Min(kept[c] / BounceRays, 0.99));
            }
            values.CopyTo(bounces, 0);
            isotropic = false;
            bounced = true;
        }

        private double Bounce(double level, int channel)
        {
            if (!bounced) return 0;
            double place = Math.Sqrt(Math.Min(1, level / Top)) * (Bounces - 1);
            int row = Math.Min(Bounces - 2, (int)place);
            double low = Square(row / (Bounces - 1.0)), high = Square((row + 1) / (Bounces - 1.0));
            double part = (level / Top - low) / (high - low);
            return bounces[row * 3 + channel] * (1 - part) + bounces[row * 3 + 3 + channel] * part;
        }

        private static Vector3 Spiral(int index)
        {
            double y = 1 - 2 * (index + 0.5) / BounceRays, angle = Math.PI * (1 + Math.Sqrt(5)) * (index + 0.5);
            double side = Math.Sqrt(1 - y * y);
            return new Vector3((float)(side * Math.Cos(angle)), (float)y, (float)(side * Math.Sin(angle)));
        }

        private static double Square(double value) { return value * value; }

        private static double Exit(double height, double cosine)
        {
            double from = Radius + height, b = from * cosine;
            return -b + Math.Sqrt(Math.Max(0, b * b + Square(Radius + Top) - from * from));
        }

        private static double Along(double height, double cosine, double distance)
        {
            double from = Radius + height;
            return Math.Sqrt(from * from + distance * distance + 2 * from * cosine * distance) - Radius;
        }

        private static double[] BuildSunTable()
        {
            var table = new double[Levels * Cosines * 3];
            for (int row = 0; row < Levels; row++)
                for (int column = 0; column < Cosines; column++)
                {
                    double level = Square(row / (Levels - 1.0)) * Top;
                    double cosine = LowestCosine + (1 - LowestCosine) * Square(column / (Cosines - 1.0));
                    double length = Exit(level, cosine), air = 0, aerosol = 0;
                    for (int step = 0; step < SunSteps; step++)
                    {
                        double near = Square((double)step / SunSteps), far = Square((step + 1.0) / SunSteps);
                        double height = Math.Max(0, Along(level, cosine, length * (near + far) / 2));
                        air += length * (far - near) * Math.Exp(-height / AirHeight);
                        aerosol += length * (far - near) * Math.Exp(-height / AerosolHeight) * Aerosol;
                    }
                    for (int c = 0; c < 3; c++) table[(row * Cosines + column) * 3 + c] = air * Air[c] + aerosol;
                }
            return table;
        }

        private static void Sunlight(double level, double cosine, double[] light)
        {
            double from = Radius + level, b = from * cosine;
            light[0] = light[1] = light[2] = 0;
            if (cosine < 0 && b * b + Radius * Radius - from * from > 0) return;
            double x = Math.Sqrt(Math.Max(0, (Math.Min(1, cosine) - LowestCosine) / (1 - LowestCosine))) * (Cosines - 1);
            double y = Math.Sqrt(Math.Min(1, level / Top)) * (Levels - 1);
            int column = Math.Min(Cosines - 2, (int)x), row = Math.Min(Levels - 2, (int)y);
            double right = x - column, down = y - row;
            for (int c = 0; c < 3; c++)
            {
                int at = (row * Cosines + column) * 3 + c, next = at + Cosines * 3;
                double depth = (sunTable[at] * (1 - right) + sunTable[at + 3] * right) * (1 - down)
                    + (sunTable[next] * (1 - right) + sunTable[next + 3] * right) * down;
                light[c] = Math.Exp(-depth);
            }
        }
    }
}
