"""
RightSight AI - CLI Interface
Command-line interface for running scans without the web UI.
"""
import sys
import json
import argparse
import logging
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.panel import Panel

import database as db
from scan_engine import run_scan
from ingestion import extract_video_id

console = Console()


def main():
    parser = argparse.ArgumentParser(
        description="⚡ RightSight AI — Content Revenue Recovery Engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python cli.py scan https://www.youtube.com/watch?v=VIDEO_ID
  python cli.py results 1
  python cli.py report 1 --format json
  python cli.py list
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Command to run')
    
    # scan command
    scan_parser = subparsers.add_parser('scan', help='Scan a YouTube video for reuploads')
    scan_parser.add_argument('url', help='YouTube video URL')
    
    # results command
    results_parser = subparsers.add_parser('results', help='Show results for a scan')
    results_parser.add_argument('scan_id', type=int, help='Scan ID')
    
    # report command
    report_parser = subparsers.add_parser('report', help='Show full report for a scan')
    report_parser.add_argument('scan_id', type=int, help='Scan ID')
    report_parser.add_argument('--format', choices=['json', 'text'], default='text', help='Output format')
    
    # list command
    subparsers.add_parser('list', help='List all scans')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
        datefmt='%H:%M:%S'
    )
    
    if args.command == 'scan':
        cmd_scan(args.url)
    elif args.command == 'results':
        cmd_results(args.scan_id)
    elif args.command == 'report':
        cmd_report(args.scan_id, args.format)
    elif args.command == 'list':
        cmd_list()


def cmd_scan(url: str):
    """Run a scan on a YouTube video."""
    console.print(Panel.fit(
        "[bold blue]⚡ RightSight AI[/bold blue]\n"
        "Find your stolen content. Reclaim your revenue.",
        border_style="blue"
    ))
    
    try:
        video_id = extract_video_id(url)
        console.print(f"\n📹 Video ID: [bold]{video_id}[/bold]")
        console.print(f"🔗 URL: {url}\n")
        
        console.print("[yellow]Starting scan... This may take several minutes.[/yellow]\n")
        
        scan_id = run_scan(url)
        
        console.print(f"\n[green]✅ Scan complete![/green] Scan ID: {scan_id}")
        console.print(f"   Run [bold]python cli.py results {scan_id}[/bold] to view results.")
        
    except ValueError as e:
        console.print(f"[red]❌ Invalid URL: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]❌ Scan failed: {e}[/red]")
        sys.exit(1)


def cmd_results(scan_id: int):
    """Display results for a scan."""
    scan = db.get_scan(scan_id)
    if not scan:
        console.print(f"[red]Scan #{scan_id} not found.[/red]")
        return
    
    source = db.get_source_video(scan['source_video_id'])
    matches = db.get_matches(scan_id)
    
    # Header
    console.print(Panel.fit(
        f"[bold]Scan #{scan_id} Results[/bold]\n"
        f"Source: {source.get('title', 'Unknown') if source else 'Unknown'}\n"
        f"Status: {scan['status']}",
        border_style="blue"
    ))
    
    if not matches:
        console.print("\n[yellow]No matches found.[/yellow]")
        return
    
    # Results table
    table = Table(title=f"Detected Matches ({len(matches)})")
    table.add_column("#", style="dim", width=3)
    table.add_column("Confidence", justify="center", width=10)
    table.add_column("Likelihood", justify="center", width=10)
    table.add_column("Title", max_width=35)
    table.add_column("Channel", max_width=15)
    table.add_column("Views", justify="right", width=10)
    table.add_column("Revenue (USD)", justify="right", width=15)
    table.add_column("Action", width=12)
    
    for i, m in enumerate(matches, 1):
        likelihood = m.get('infringement_likelihood', 'none')
        lk_style = {
            'high': 'bold red',
            'medium': 'bold yellow',
            'low': 'blue',
            'none': 'dim',
        }.get(likelihood, 'dim')
        
        conf = f"{m.get('confidence', 0):.0%}"
        views = f"{m.get('candidate_views', 0):,}"
        rev = f"${m.get('estimated_revenue_low', 0):.0f}–${m.get('estimated_revenue_high', 0):.0f}"
        
        table.add_row(
            str(i),
            conf,
            f"[{lk_style}]{likelihood.upper()}[/{lk_style}]",
            (m.get('candidate_title', '') or '')[:35],
            (m.get('candidate_channel', '') or '')[:15],
            views,
            rev,
            m.get('recommended_action', '').replace('_', ' '),
        )
    
    console.print(table)
    
    # Summary
    total_rev_low = sum(m.get('estimated_revenue_low', 0) for m in matches)
    total_rev_high = sum(m.get('estimated_revenue_high', 0) for m in matches)
    total_views = sum(m.get('candidate_views', 0) or m.get('estimated_views', 0) for m in matches)
    
    console.print(f"\n📊 Total estimated revenue lost: [bold red]${total_rev_low:.2f} – ${total_rev_high:.2f} USD[/bold red]")
    console.print(f"👁️ Total views captured: [bold]{total_views:,}[/bold]")
    console.print(f"\n📄 Full report: [bold]python cli.py report {scan_id}[/bold]")


def cmd_report(scan_id: int, fmt: str):
    """Display or export the full report."""
    report = db.get_report(scan_id)
    if not report:
        console.print(f"[red]Report for scan #{scan_id} not found.[/red]")
        return
    
    if fmt == 'json':
        print(report.get('report_json', '{}'))
    else:
        # Print DMCA drafts
        if report.get('dmca_draft'):
            console.print(Panel(report['dmca_draft'], title="DMCA Draft(s)", border_style="yellow"))
        
        # Print JSON summary
        try:
            data = json.loads(report['report_json'])
            console.print_json(json.dumps(data.get('scan_summary', {}), indent=2))
        except (json.JSONDecodeError, TypeError):
            console.print("[yellow]Could not parse report JSON.[/yellow]")


def cmd_list():
    """List all scans."""
    scans = db.get_all_scans()
    
    if not scans:
        console.print("[yellow]No scans found. Run a scan first.[/yellow]")
        return
    
    table = Table(title="All Scans")
    table.add_column("ID", width=5)
    table.add_column("Video", max_width=40)
    table.add_column("Status", width=12)
    table.add_column("Candidates", justify="right", width=10)
    table.add_column("Matches", justify="right", width=8)
    table.add_column("Created", width=18)
    
    for s in scans:
        status_style = {
            'complete': 'green',
            'error': 'red',
        }.get(s['status'], 'yellow')
        
        table.add_row(
            str(s['id']),
            (s.get('video_title', '') or 'Unknown')[:40],
            f"[{status_style}]{s['status'].upper()}[/{status_style}]",
            str(s.get('candidate_count', 0)),
            str(s.get('match_count', 0)),
            (s.get('created_at', '') or '')[:16],
        )
    
    console.print(table)


if __name__ == '__main__':
    main()
