"""Browser checks for history and dashboard with mocked API responses."""
import json
from pathlib import Path
from playwright.sync_api import expect
from test_batch_interface import result_image, image_bytes

BASE = 'http://127.0.0.1:8000'
FRONTEND = Path(__file__).resolve().parents[1] / 'frontend'


def setup(page, *, published=True):
    posts = []
    row = {'inspection_id': 42, 'inspection_date': '2026-12-01T12:00:00',
           'inspection_status': 'Completed', 'building_id': 1, 'building_name': 'Test Hospital',
           'building_type': 'Hospital', 'zone_id': 2, 'zone_name': 'Hall', 'floor_number': 0,
           'safety_status': 'Potentially Blocked', 'image_count': 2,
           'analysis_available': True, 'original_image_available': True,
           'report_id': 7 if published else None, 'report_available': published,
           'pdf_available': published, 'report_state': 'Ready' if published else 'Not generated'}
    single = {**row, 'inspection_id': 43, 'image_count': 1, 'safety_status': 'Requires Review',
              'report_id': 8, 'report_available': True, 'pdf_available': True, 'report_state': 'Ready'}
    images = [result_image(1, 'Potentially Blocked'), result_image(2, 'Requires Review')]
    for item in images:
        item['original_image_available'] = True
        item['original_image_url'] = f'/api/inspections/42/images/{item["image_id"]}/image'
    summary = {k: sum(i['analysis_results']['inspection_summary'][k] for i in images)
               for k in images[0]['analysis_results']['inspection_summary']}
    def route(r):
        path = r.request.url.removeprefix(BASE).split('?', 1)[0]
        if path == '/api/inspections':
            data = {'inspections': [row, single], 'total': 2}
        elif path == '/api/buildings':
            data = [{'building_id': 1, 'building_name': 'Test Hospital', 'zone_count': 1}]
        elif path == '/api/inspections/42/history-detail':
            data = {'inspection': row, 'history': row, 'image_count': 2, 'images': images,
                    'inspection_summary': summary, 'overall_status': 'Potentially Blocked',
                    'requires_manual_review': True, 'count_basis': 'image_observations_not_unique_objects'}
        elif path == '/api/inspections/42/report/batch/publish':
            assert r.request.method == 'POST'
            posts.append(path); data = {'report_status': 'ready'}
        elif path == '/batch_report.html':
            r.fulfill(content_type='text/html', body='<h1>Combined report</h1>'); return
        elif path.startswith('/inspection-images/') or path.endswith('/image'):
            r.fulfill(content_type='image/png', body=image_bytes()); return
        elif path.lstrip('/') in {'history.html', 'history.js', 'style.css', 'inspection_viewer.js', 'index.html', 'dashboard.js'}:
            f = FRONTEND / path.lstrip('/')
            r.fulfill(content_type={'.html':'text/html','.js':'application/javascript','.css':'text/css'}[f.suffix], body=f.read_bytes()); return
        else:
            r.fulfill(status=404, body=''); return
        r.fulfill(content_type='application/json', body=json.dumps(data))
    page.route(f'{BASE}/**', route)
    return posts


def test_history_switches_saved_images_and_report_links(page):
    setup(page)
    page.goto(f'{BASE}/history.html')
    row = page.locator('#records tr').filter(has_text='RASD-INS-42')
    expect(row).to_contain_text('2 images')
    expect(row.get_by_role('link', name='View report')).to_have_attribute('href', 'batch_report.html?inspection_id=42')
    expect(row.get_by_role('link', name='PDF')).to_have_attribute('href', '/api/inspections/42/report/batch/pdf')
    single = page.locator('#records tr').filter(has_text='RASD-INS-43')
    expect(single.get_by_role('link', name='View report')).to_have_attribute('href', 'report.html?inspection_id=43')
    row.get_by_role('link', name='View analysis').click()
    expect(page.locator('#historyFindings')).to_contain_text('fire hose')
    expect(page.locator('.iv-viewer')).to_have_count(1)
    page.get_by_role('button', name='Image 2', exact=True).click()
    expect(page.locator('#historyFindings')).to_contain_text('exit sign')
    expect(page.locator('#selectedImageStatus')).to_contain_text('Image 2 of 2')
    expect(page.locator('.iv-viewer')).to_have_count(1)
    expect(page.locator('#detailStatus')).to_contain_text('Potentially Blocked')


def test_history_generation_uses_batch_publish(page):
    posts = setup(page, published=False)
    page.goto(f'{BASE}/history.html')
    row = page.locator('#records tr').filter(has_text='RASD-INS-42')
    row.get_by_role('button', name='Generate report').click()
    expect(page).to_have_url(f'{BASE}/batch_report.html?inspection_id=42')
    assert posts == ['/api/inspections/42/report/batch/publish']


def test_dashboard_counts_inspections_and_uses_correct_report_links(page):
    setup(page)
    page.goto(f'{BASE}/index.html')
    expect(page.locator('#dashTotal')).to_have_text('2')
    expect(page.locator('#dashReports')).to_have_text('2')
    row = page.locator('#dashRecent tr').filter(has_text='RASD-INS-42')
    expect(row).to_contain_text('2 images')
    expect(row.get_by_role('link', name='View report')).to_have_attribute('href', 'batch_report.html?inspection_id=42')
    single = page.locator('#dashRecent tr').filter(has_text='RASD-INS-43')
    expect(single.get_by_role('link', name='View report')).to_have_attribute('href', 'report.html?inspection_id=43')
