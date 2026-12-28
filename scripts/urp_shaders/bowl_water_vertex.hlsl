if (_VehicleTop != 0) {
    float height = SAMPLE_TEXTURE2D_LOD(_WaterHeight, sampler_WaterHeight, WaveUV(TransformObjectToWorld(a.position)), 0).r;
    a.position.y = (height + a.position.y) * 2 * _FluidExtents.y;
}
