half LayerWeight(half4 map, float3 channel, float invert, half painted, float contrast, float feather, float flood) {
    half height = channel.x != 0 ? map.g : map.r;
    height = channel.y != 0 ? map.b : height;
    height = channel.z != 0 ? map.a : height;
    height = invert != 0 ? 1 - height : height;
    float blend = saturate((painted + flood) * 2 + height - 1);
    // 0.2176 is mid grey in linear space, the pivot of the graph contrast node.
    return saturate(((blend - 0.21763764) * contrast + 0.21763764) / max(feather, 0.0001));
}
