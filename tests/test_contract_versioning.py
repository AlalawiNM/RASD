"""Independent tests for the interface contract; no GPU, MySQL or Gemini needed."""
import copy
import tempfile
import unittest
from pathlib import Path
from ai.model_provenance import build_provenance, file_sha256, validate_inspection


def sample():
    obj = dict(detected_class='exit_sign', confidence_score=.9, bbox_x=10., bbox_y=10., bbox_width=30., bbox_height=15.)
    checked = dict(obj, status='Requires Review', status_reason='Review sign visibility.', access_region=None,
                   obstruction_findings=[], significant_obstacles=[], conflicting_detections=[])
    provenance = build_provenance({'weights_sha256':'a'*64}, {'weights_sha256':'b'*64}, {'pipeline':'c'*64})
    return dict(analysis_status='completed', image_name='sample.jpg', image_width=100, image_height=100,
                safety_objects=[obj], obstacles=[], conflicting_detections=[], safety_analysis=[checked], review_alerts=[],
                overall_status='Requires Review', requires_manual_review=True, analysis_version='2.0',
                inspection_summary=dict(total_safety_objects=1,total_obstacles=0,potentially_blocked=0,requires_review=1,no_obstruction_detected=0,total_review_alerts=0),
                annotated_filename='sample_inspection.jpg', result_filename='sample_inspection.json',
                contract_version='1.0', model_provenance=provenance)


class ContractTests(unittest.TestCase):
    def test_valid(self): validate_inspection(sample(), 'sample.jpg')
    def test_bad_confidence(self):
        d=sample(); d['safety_objects'][0]['confidence_score']=99
        with self.assertRaises(ValueError): validate_inspection(d,'sample.jpg')
    def test_bad_box(self):
        d=sample(); d['safety_analysis'][0]['bbox_x']=90
        with self.assertRaises(ValueError): validate_inspection(d,'sample.jpg')
    def test_bad_count(self):
        d=sample(); d['inspection_summary']['total_safety_objects']=3
        with self.assertRaises(ValueError): validate_inspection(d,'sample.jpg')
    def test_bad_status(self):
        d=sample(); d['overall_status']='Safe'
        with self.assertRaises(ValueError): validate_inspection(d,'sample.jpg')
    def test_no_false_safe(self):
        d=sample(); d['safety_objects']=[]; d['safety_analysis']=[]
        d['inspection_summary'].update(total_safety_objects=0,requires_review=0)
        d['review_alerts']=[{'alert_type':'No Safety Objects Detected','status':'Requires Review','reason':'No objects detected'}]
        d['inspection_summary']['total_review_alerts']=1
        validate_inspection(d,'sample.jpg')
        d['overall_status']='No Obstruction Detected'; d['requires_manual_review']=False
        with self.assertRaises(ValueError): validate_inspection(d,'sample.jpg')
    def test_hash_changes_with_weights(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'best.pt'; p.write_bytes(b'weights one'); one=file_sha256(p)
            p.write_bytes(b'weights two'); two=file_sha256(p)
            self.assertNotEqual(one,two)
    def test_release_changes_with_configuration(self):
        a={'weights_sha256':'a'*64,'imgsz':640}; b={'weights_sha256':'b'*64}; c={'code':'c'*64}
        one=build_provenance(a,b,c); self.assertEqual(one,build_provenance(a,b,c))
        a['imgsz']=960; self.assertNotEqual(one['release_id'],build_provenance(a,b,c)['release_id'])
    def test_missing_lineage(self):
        d=sample(); del d['model_provenance']
        with self.assertRaises(ValueError): validate_inspection(d,'sample.jpg')

if __name__=='__main__': unittest.main()
