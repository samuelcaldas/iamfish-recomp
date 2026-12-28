"""Require a producer, ordered resource reads and a specific consumer, not a feature count."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from urp_evidence import pass_gaps, volume_verified


class PassProofTests(unittest.TestCase):
    def setUp(self):
        self.trace = dict(script='WaterDepthPrePass.cs', active=True, producer='WaterDepth',
                          before=200, after=301, produced=['_WaterDepthTexture'],
                          sampled=['_WaterDepthTexture'], consumer='ParticleClip')

    def test_individual_pass_contract(self):
        resources = ['_WaterDepthTexture']
        for invalid in (dict(script='Fog.cs'), dict(active=False), dict(after=199),
                        dict(sampled=[]), dict(produced=[]), dict(consumer='')):
            with self.subTest(invalid=invalid):
                self.assertTrue(pass_gaps('WaterDepthPrePass.cs', resources, {**self.trace, **invalid}))
        self.assertEqual(pass_gaps('WaterDepthPrePass.cs', resources, self.trace), [])

    def test_volume_requires_mapped_component_and_observed_consumption(self):
        row = dict(mapped_unverified=True, type='HDRP Fog')
        trace = dict(type='HDRP Fog', active=True, compared=['meanFreePath'], consumed=['meanFreePath'])
        self.assertTrue(volume_verified(row, trace))
        self.assertFalse(volume_verified(row, {**trace, 'consumed': []}))
        self.assertFalse(volume_verified(row, {**trace, 'active': False}))
        self.assertFalse(volume_verified({**row, 'mapped_unverified': False}, trace))
