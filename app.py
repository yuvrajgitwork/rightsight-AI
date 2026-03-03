"""
RightSight AI - Flask Web Application
Local browser UI for scanning, viewing results, and generating reports.
"""
import json
import logging
import threading
from flask import Flask, render_template, request, redirect, url_for, jsonify, Response

import database as db
from scan_engine import run_scan
from ingestion import extract_video_id
from config import FLASK_HOST, FLASK_PORT, FLASK_DEBUG

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    datefmt='%H:%M:%S'
)

app = Flask(__name__)
app.secret_key = 'rightsight-local-dev-key'

# Track running scans
_running_scans = {}


@app.route('/')
def index():
    """Home page — scan form + recent scans."""
    scans = db.get_all_scans()
    return render_template('index.html', scans=scans)


@app.route('/scan', methods=['POST'])
def start_scan():
    """Start a new scan from a YouTube URL."""
    youtube_url = request.form.get('youtube_url', '').strip()
    
    if not youtube_url:
        return redirect(url_for('index'))
    
    try:
        video_id = extract_video_id(youtube_url)
    except ValueError as e:
        return render_template('index.html', scans=db.get_all_scans(),
                             error=f"Invalid YouTube URL: {e}")
    
    url = f"https://www.youtube.com/watch?v={video_id}"
    
    # Create scan record first
    scan_id = db.create_scan(video_id)
    db.update_scan(scan_id, status='pending', progress_pct=0, 
                   progress_msg='Starting scan...')
    
    # Store minimal source video
    db.insert_source_video({
        'id': video_id,
        'url': url,
        'title': f'Loading... ({video_id})',
    })
    
    # Run scan in background thread
    def _run_in_thread():
        try:
            run_scan(youtube_url)
        except Exception as e:
            logging.error(f"Scan thread error: {e}")
            db.update_scan(scan_id, status='error', error_message=str(e)[:500])
    
    thread = threading.Thread(target=_run_in_thread, daemon=True)
    thread.start()
    _running_scans[scan_id] = thread
    
    return redirect(url_for('scan_status', scan_id=scan_id))


@app.route('/scan/<int:scan_id>')
def scan_status(scan_id):
    """Scan progress / status page."""
    scan = db.get_scan(scan_id)
    if not scan:
        return redirect(url_for('index'))
    
    source_video = db.get_source_video(scan.get('source_video_id', ''))
    
    if scan['status'] == 'complete':
        return redirect(url_for('scan_results', scan_id=scan_id))
    
    return render_template('scan_status.html', scan=scan, source_video=source_video)


@app.route('/scan/<int:scan_id>/progress')
def scan_progress(scan_id):
    """API endpoint for polling scan progress."""
    scan = db.get_scan(scan_id)
    if not scan:
        return jsonify({'error': 'Scan not found'}), 404
    
    return jsonify({
        'status': scan['status'],
        'progress_pct': scan.get('progress_pct', 0),
        'progress_msg': scan.get('progress_msg', ''),
        'candidate_count': scan.get('candidate_count', 0),
        'match_count': scan.get('match_count', 0),
        'error_message': scan.get('error_message', ''),
    })


@app.route('/scan/<int:scan_id>/results')
def scan_results(scan_id):
    """Results page with matches and scores."""
    scan = db.get_scan(scan_id)
    if not scan:
        return redirect(url_for('index'))
    
    source_video = db.get_source_video(scan.get('source_video_id', ''))
    matches = db.get_matches(scan_id)
    
    # Parse matched_regions JSON for each match
    for m in matches:
        if m.get('matched_regions'):
            try:
                m['matched_regions_parsed'] = json.loads(m['matched_regions'])
            except (json.JSONDecodeError, TypeError):
                m['matched_regions_parsed'] = []
        else:
            m['matched_regions_parsed'] = []
    
    return render_template('results.html', scan=scan, source_video=source_video,
                         matches=matches)


@app.route('/scan/<int:scan_id>/report')
def scan_report(scan_id):
    """Full HTML report page."""
    report = db.get_report(scan_id)
    if not report or not report.get('report_html'):
        return redirect(url_for('scan_results', scan_id=scan_id))
    
    return Response(report['report_html'], content_type='text/html')


@app.route('/scan/<int:scan_id>/report/json')
def scan_report_json(scan_id):
    """JSON report download."""
    report = db.get_report(scan_id)
    if not report or not report.get('report_json'):
        return jsonify({'error': 'Report not found'}), 404
    
    return Response(
        report['report_json'],
        content_type='application/json',
        headers={'Content-Disposition': f'attachment; filename=rightsight_report_{scan_id}.json'}
    )


@app.route('/scan/<int:scan_id>/dmca')
def scan_dmca(scan_id):
    """DMCA draft text page."""
    report = db.get_report(scan_id)
    scan = db.get_scan(scan_id)
    
    if not report or not report.get('dmca_draft'):
        return redirect(url_for('scan_results', scan_id=scan_id))
    
    return render_template('dmca.html', scan=scan, dmca_draft=report['dmca_draft'])


@app.template_filter('format_timestamp')
def format_timestamp_filter(seconds):
    """Jinja2 filter: format seconds to HH:MM:SS."""
    try:
        seconds = int(seconds or 0)
    except (ValueError, TypeError):
        return "0:00"
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


@app.template_filter('format_number')
def format_number_filter(n):
    """Jinja2 filter: format number with commas."""
    try:
        return f"{int(n):,}"
    except (ValueError, TypeError):
        return "0"


@app.template_filter('confidence_class')
def confidence_class_filter(likelihood):
    """Jinja2 filter: CSS class for infringement likelihood."""
    return {
        'high': 'text-red-500',
        'medium': 'text-amber-500',
        'low': 'text-blue-500',
        'none': 'text-gray-500',
    }.get(str(likelihood).lower(), 'text-gray-500')


if __name__ == '__main__':
    # Initialize database
    db.init_db()
    
    print("""
    ╔══════════════════════════════════════════════════╗
    ║       ⚡ RightSight AI — Revenue Recovery       ║
    ║   Find your stolen content. Reclaim your revenue.║
    ╠══════════════════════════════════════════════════╣
    ║   Open: http://{host}:{port}                    ║
    ╚══════════════════════════════════════════════════╝
    """.format(host=FLASK_HOST, port=FLASK_PORT))
    
    app.run(host=FLASK_HOST, port=FLASK_PORT, debug=FLASK_DEBUG)
