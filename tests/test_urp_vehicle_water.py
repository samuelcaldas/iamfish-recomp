import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from urp_vehicle_water import ACCESSORS, MARKER, ONCE_ACCESSORS, cpu_surface  # noqa: E402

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
        self.assertEqual(patched.count('\n\t\tUploadSurface();'), 2)
        self.assertEqual(patched.count('{'), patched.count('}'))

    def test_patch_is_idempotent(self):
        patched = cpu_surface(SOURCE)
        self.assertIn(MARKER, patched)
        self.assertEqual(cpu_surface(patched), patched)

    def test_surface_is_sent_when_drawn_and_not_at_each_step(self):
        patched = cpu_surface(SOURCE)
        step = patched[patched.index('public void DispatchJob()'):patched.index('public void SwapSimulationProcess')]
        self.assertIn('_surfaceChanged = true;', step)
        self.assertNotIn('UploadSurface', step)
        self.assertIn('water.isVisible', patched)

    def test_project_with_the_earlier_patch_is_brought_up_to_date(self):
        patched = cpu_surface(SOURCE)
        earlier = patched.replace(ONCE_ACCESSORS, ACCESSORS).replace('\t\t_surfaceChanged = false;\n', '')
        earlier = earlier.replace('_surfaceChanged = true;', 'UploadSurface();')
        self.assertNotIn('_surfaceChanged', earlier)
        self.assertEqual(cpu_surface(earlier), patched)

    def test_unknown_source_is_rejected(self):
        with self.assertRaises(ValueError):
            cpu_surface('public class Other {}')


if __name__ == '__main__':
    unittest.main()
