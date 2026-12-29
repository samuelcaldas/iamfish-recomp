"""Turn the compiled expressions of a VFX Graph asset into readable text. Used by census_effects.py."""
OPERATIONS = (
    'None Value Combine2f Combine3f Combine4f ExtractComponent DeltaTime TotalTime SystemSeed LocalToWorld '
    'WorldToLocal FrameIndex PlayRate UnscaledDeltaTime ManagerMaxDeltaTime ManagerFixedTimeStep GameDeltaTime '
    'GameUnscaledDeltaTime GameSmoothDeltaTime GameTotalTime GameUnscaledTotalTime GameTotalTimeSinceSceneLoad '
    'GameTimeScale Sin Cos Tan ASin ACos ATan Abs Sign Saturate Ceil Round Frac Floor Log2 Mul Divide Add Subtract '
    'Min Max Pow ATan2 TRSToMatrix InverseMatrix InverseTRSMatrix TransposeMatrix ExtractPositionFromMatrix '
    'ExtractAnglesFromMatrix ExtractScaleFromMatrix TransformMatrix TransformPos TransformVec TransformDir '
    'TransformVector4 Vector3sToMatrix Vector4sToMatrix MatrixToVector3s MatrixToVector4s SampleCurve SampleGradient '
    'SampleMeshFloat SampleMeshFloat2 SampleMeshFloat3 SampleMeshFloat4 SampleMeshColor BakeCurve BakeGradient '
    'BitwiseLeftShift BitwiseRightShift BitwiseOr BitwiseAnd BitwiseXor BitwiseComplement CastUintToFloat '
    'CastIntToFloat CastFloatToUint CastIntToUint CastFloatToInt CastUintToInt RGBtoHSV HSVtoRGB Condition Branch '
    'GenerateRandom GenerateFixedRandom ExtractMatrixFromMainCamera ExtractFOVFromMainCamera '
    'ExtractNearPlaneFromMainCamera ExtractFarPlaneFromMainCamera ExtractAspectRatioFromMainCamera '
    'ExtractPixelDimensionsFromMainCamera GetBufferFromMainCamera LogicalAnd LogicalOr LogicalNot').split()
OPERANDS = {'ExtractComponent': 1, 'Combine2f': 2, 'Combine3f': 3, 'Combine4f': 4, 'TRSToMatrix': 3, 'Branch': 3,
            'Condition': 3, 'GenerateRandom': 2, 'GenerateFixedRandom': 2, 'SampleCurve': 2, 'SampleGradient': 2,
            'Mul': 2, 'Divide': 2, 'Add': 2, 'Subtract': 2, 'Min': 2, 'Max': 2, 'Pow': 2, 'ATan2': 2,
            'TransformMatrix': 2, 'TransformPos': 2, 'TransformVec': 2, 'TransformDir': 2, 'BitwiseLeftShift': 2,
            'BitwiseRightShift': 2, 'BitwiseOr': 2, 'BitwiseAnd': 2, 'BitwiseXor': 2, 'LogicalAnd': 2, 'LogicalOr': 2,
            'Vector3sToMatrix': 4, 'Vector4sToMatrix': 4}
SOURCES = {'None', 'DeltaTime', 'TotalTime', 'SystemSeed', 'LocalToWorld', 'WorldToLocal', 'FrameIndex', 'PlayRate'}
TIME = 65535


def gradient(value):
    colors = [[round(value[f'ctime{i}'] / TIME, 3)] + [round(value[f'key{i}'][c], 4) for c in 'rgb']
              for i in range(value['m_NumColorKeys'])]
    alphas = [[round(value[f'atime{i}'] / TIME, 3), round(value[f'key{i}']['a'], 4)]
              for i in range(value['m_NumAlphaKeys'])]
    return {'colors': colors, 'alphas': alphas}


def plain(value, names):
    """Shorten one serialized value: asset name, curve keys, gradient keys, vector or number."""
    if isinstance(value, float):
        return round(value, 5)
    if not isinstance(value, dict):
        return value
    if 'fileID' in value:
        return names.get(value.get('guid'), 'null' if value['fileID'] == 0 else value.get('guid'))
    if 'm_Curve' in value:
        return {'curve': [[round(k['time'], 3), round(k['value'], 4)] for k in value['m_Curve']]}
    if 'key0' in value:
        return gradient(value)
    return [plain(item, names) for item in value.values()]


class Expressions:
    def __init__(self, info, names):
        self.items = info['m_Expressions']['m_Expressions']
        self.values = {entry['m_ExpressionIndex']: plain(entry['m_Value'], names)
                       for sheet in info['m_PropertySheet'].values() for entry in sheet['m_Array']}
        self.exposed = {entry['index']: entry['nameId'] for entry in info['m_ExposedExpressions']}

    def text(self, index):
        """Readable form of one expression. Exposed values show as <name=default>."""
        if index in self.exposed:
            return f'<{self.exposed[index]}={self.values.get(index)}>'
        if index in self.values:
            return str(self.values[index])
        item = self.items[index]
        name = OPERATIONS[item['op']] if item['op'] < len(OPERATIONS) else f"Op{item['op']}"
        data = [item[f'data[{i}]'] for i in range(4)]
        if name in SOURCES:
            return name
        count = OPERANDS.get(name, 1)
        inputs = [self.text(entry) for entry in data[:count] if entry >= 0]
        extra = [f'#{entry}' for entry in data[count:3] if entry >= 0]
        return f"{name}({', '.join(inputs + extra)})"

    def table(self, entries):
        return {entry['nameId']: self.text(entry['index']) for entry in entries}


def readable_effect(asset, names):
    info = asset['m_Infos']
    expressions = Expressions(info, names)
    systems = []
    for system in asset.get('m_Systems') or []:
        tasks = [{'program': plain(task['processor'], names), 'type': task['type'],
                  'values': expressions.table(task['values'])} for task in system['tasks']]
        limits = expressions.table(e for e in system.get('values', []) if 'oop' in e['nameId'])
        systems.append({'name': system['name'], 'kind': 'spawner' if system['type'] == 0 else 'particles',
                        'capacity': system['capacity'], 'inputs': [b['index'] for b in system['buffers']
                        if b['nameId'].startswith('spawner')], 'tasks': tasks, 'loop': limits})
    return {'initial_event': info['m_InitialEventName'], 'prewarm': [info['m_PreWarmStepCount'],
            info['m_PreWarmDeltaTime']], 'exposed': {n: expressions.values.get(i) for i, n in
            expressions.exposed.items()}, 'systems': systems,
            'events': [e['name'] for e in asset.get('m_Infos', {}).get('m_Events', asset.get('m_Events', [])) or []]}
