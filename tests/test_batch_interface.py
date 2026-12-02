"""Browser checks with mocked API; no real inspection records are written."""
import json
from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import expect

FRONTEND = Path(__file__).resolve().parents[1] / 'frontend'
BASE = 'http://127.0.0.1:8000'


def image_bytes():
    stream = BytesIO()
    Image.new('RGB', (100, 100), 'white').save(stream, 'PNG')
    return stream.getvalue()


def result_image(i, status):
    return {'image_id': i, 'original_filename': f'photo{i}.png',
            'stored_filename': f'{i}.png', 'annotated_image_url': f'/inspection-images/{i}.png',
            'analysis_results': {'image_width':100, 'image_height':100, 'overall_status':status,
                'requires_manual_review':True, 'review_alerts':[], 'obstacles':[],
                'conflicting_detections':[], 'inspection_summary':{'total_safety_objects':1,
                    'potentially_blocked':int(status=='Potentially Blocked'), 'total_obstacles':0,
                    'requires_review':int(status=='Requires Review'), 'no_obstruction_detected':0,'total_review_alerts':0},
                'safety_analysis':[{'detected_class':'fire_hose' if i==1 else 'exit_sign',
                    'confidence_score':0.9,'bbox_x':10,'bbox_y':10,'bbox_width':30,'bbox_height':30,
                    'status':status,'status_reason':'Check on site.'}]}}


def setup(page):
    posts=[]
    paths=[]
    def route(r):
        path=r.request.url.removeprefix(BASE).split("?", 1)[0]
        if path=='/api/buildings': data=[{'building_id':1,'building_name':'Test Hospital','building_type':'Hospital'}]
        elif path=='/api/buildings/1/zones': data=[{'zone_id':2,'zone_name':'Hall','floor_number':0}]
        elif path=='/api/upload/batch':
            posts.append(r.request.post_data_buffer or b'')
            data={'inspection_id':12,'images':[result_image(1,'Potentially Blocked'),result_image(2,'Requires Review')]}
        elif path=='/api/upload':
            posts.append(r.request.post_data_buffer or b'')
            data={'inspection_id':13,**result_image(1,'Potentially Blocked')}
        elif path=='/api/inspections/12/report/batch/publish':
            assert r.request.method == 'POST'
            paths.append(path)
            data={'report_status':'ready','inspection_id':12}
        elif path=='/api/inspections/12/report/batch':
            assert r.request.method == 'GET'
            from ai.report_generation import batch_report as br
            from test_batch_report import advice
            images=[]
            for i,status in enumerate(('Potentially Blocked','Requires Review'),1):
                item=result_image(i,status)
                a=item['analysis_results']
                name=f'{i:032x}.png'
                a.update(image_name=name,analysis_status='completed')
                images.append({'image_id':i,'analysis_id':i,'stored_filename':name,'analysis_results':a})
            source=br.build_batch_input({'inspection':{'inspection_id':12,'building_name':'Test Hospital','zone_name':'Hall'},'image_count':2,'images':images,'overall_status':'Potentially Blocked','requires_manual_review':True,'inspection_summary':{'total_safety_objects':2,'total_obstacles':0,'potentially_blocked':1,'requires_review':1,'no_obstruction_detected':0,'total_review_alerts':0}})
            from unittest.mock import patch
            with patch.object(br,'_request_narrative',side_effect=advice):
                data=br.generate_batch_report(source,model='test-model')
        elif path.startswith('/inspection-images/') or path.endswith('/image'):
            paths.append(path);r.fulfill(content_type='image/png',body=image_bytes());return
        elif path.lstrip('/') in {'analysis.html','inspection_viewer.js','analysis_batch.js','style.css','batch_report.html','batch_report.js'}:
            f=FRONTEND/path.lstrip('/')
            if not f.exists():r.fulfill(status=404,body='');return
            mime={'.html':'text/html','.js':'application/javascript','.css':'text/css'}[f.suffix]
            r.fulfill(content_type=mime,body=f.read_bytes());return
        else:r.fulfill(status=404,body='');return
        r.fulfill(content_type='application/json',body=json.dumps(data))
    page.route(f'{BASE}/**',route)
    page.goto(f'{BASE}/analysis.html')
    page.select_option('#analysisBuilding','1')
    page.select_option('#analysisZone','2')
    return posts,paths


def files(n):
    return [{'name':f'photo{i}.png','mimeType':'image/png','buffer':image_bytes()} for i in range(1,n+1)]


def test_batch_preview_remove_and_limit(page):
    setup(page)
    page.locator('#inspectionImage').set_input_files(files(3))
    expect(page.locator('#selectedImages .batch-file')).to_have_count(3)
    page.get_by_role('button',name='Remove photo2.png').click()
    expect(page.locator('#selectedImages .batch-file')).to_have_count(2)
    page.locator('#inspectionImage').set_input_files(files(9))
    expect(page.locator('#analysisMessage')).to_contain_text('up to 10')
    expect(page.locator('#selectedImages .batch-file')).to_have_count(2)


def test_batch_upload_and_switch_evidence(page):
    posts,paths=setup(page)
    page.locator('#inspectionImage').set_input_files(files(2))
    page.locator('#analyzeImageBtn').click()
    expect(page.locator('#analysisStatus')).to_have_text('Completed')
    expect(page.locator('#batchSummary')).to_contain_text('2 safety-object observations')
    expect(page.locator('#findingsResultsList')).to_contain_text('Fire Hose')
    expect(page.locator('#generateReportBtn')).to_have_attribute('aria-disabled','false')
    page.get_by_role('button',name='Image 2: photo2.png').click()
    expect(page.locator('#findingsResultsList')).to_contain_text('Exit Sign')
    expect(page.locator('#summaryStatus')).to_have_text('Requires Review')
    expect(page.locator('.iv-viewer')).to_have_count(1)
    assert '/api/inspections/12/images/1/image' in paths
    assert '/api/inspections/12/images/2/image' in paths
    assert len(posts)==1 and posts[0].count(b'name="images"')==2


def test_single_image_preserves_report_action(page):
    posts,paths=setup(page)
    page.locator('#inspectionImage').set_input_files(files(1))
    page.locator('#analyzeImageBtn').click()
    expect(page.locator('#analysisStatus')).to_have_text('Completed')
    expect(page.locator('#generateReportBtn')).to_have_attribute('aria-disabled','false')
    expect(page.locator('#batchSummary')).to_be_hidden()
    assert '/api/inspections/13/image' in paths
    assert len(posts)==1 and b'name="image"' in posts[0]


def test_combined_report_action_and_image_linked_findings(page):
    _,paths=setup(page)
    page.locator('#inspectionImage').set_input_files(files(2))
    page.locator('#analyzeImageBtn').click()
    expect(page.locator('#analysisStatus')).to_have_text('Completed')
    page.locator('#generateReportBtn').click()
    expect(page.locator('#batchStatus')).to_have_text('Report ready')
    expect(page.locator('#batchDocument')).to_be_visible()
    expect(page.locator('#batchEvidence section')).to_have_count(2)
    expect(page.locator('#batchEvidence section').nth(0)).to_contain_text('IMG-01-F-001')
    expect(page.locator('#batchEvidence section').nth(1)).to_contain_text('IMG-02-F-001')
    expect(page.locator('#batchDownload')).to_be_enabled()
    assert '/api/inspections/12/report/batch/publish' in paths
