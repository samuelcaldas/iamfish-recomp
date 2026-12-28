import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from urp_vehicle_water import MARKER, cpu_surface  # noqa: E402

SOURCE = '''public class VehicularWaterSim
{
	private RenderTexture _springTex;

	private RenderTexture _springOutTex;

	private RenderTexture _normTex;

	private ComputeBuffer _springPositionsBuffer;

	private ComputeBuffer _spring1DVelocityBuffer;

	public RenderTexture SpringTex => _springTex;

	public RenderTexture NormTex => _normTex;

	public void DispatchCompute()
	{
		_cs.Dispatch(_velKernel, 1, 1, 1);
	}

	public void DispatchJob()
	{
		if (!_cs)
		{
			return;
		}
		RunJobs();
		_springPositionsBuffer.SetData(SpringPositionsNativeArray);
		_cs.Dispatch(_normKernel, 1, 1, 1);
	}

	public void SwapSimulationProcess(bool currentlyUsingJob)
	{
		_springPositionsBuffer.GetData(array);
	}

	public void ChangeSimResolution(int oldRes, int newRes)
	{
		_springOutTex = CreateTexture(1);
		_springTex = CreateTexture(1);
		Copy();
		ResetComputeBuffers(len);
	}

	public void Reset()
	{
		Fill();
		_springOutTex = CreateTexture(1);
		if (_cs != null)
		{
			_cs.Dispatch(_resetKernel, 1, 1, 1);
		}
	}

	private void ResetComputeBuffers(int len)
	{
		_springPositionsBuffer = new ComputeBuffer(len, 4);
	}

	public void Dispose()
	{
		if (_springPositionsBuffer != null)
		{
			_springPositionsBuffer.Dispose();
		}
		if (_spring1DVelocityBuffer != null)
		{
			_spring1DVelocityBuffer.Dispose();
		}
		Finish();
	}

	private RenderTexture CreateTexture(int res)
	{
		return null;
	}
}
'''


class VehicleWaterTests(unittest.TestCase):
    def test_surface_no_longer_needs_the_gpu(self):
        patched = cpu_surface(SOURCE)
        for gone in ('_cs.', 'ComputeBuffer', 'RenderTexture', '_springOutTex'):
            self.assertNotIn(gone, patched)
        for kept in ('RunJobs();', 'Copy();', 'Fill();', 'Finish();'):
            self.assertIn(kept, patched)
        self.assertEqual(patched.count('\t\tUploadSurface();'), 3)
        self.assertEqual(patched.count('{'), patched.count('}'))

    def test_patch_is_idempotent(self):
        patched = cpu_surface(SOURCE)
        self.assertIn(MARKER, patched)
        self.assertEqual(cpu_surface(patched), patched)

    def test_unknown_source_is_rejected(self):
        with self.assertRaises(ValueError):
            cpu_surface('public class Other {}')


if __name__ == '__main__':
    unittest.main()
