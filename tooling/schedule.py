#!/usr/bin/env python3
"""Render the supersurf.rgoswami.me portal and workshop pages into the assembled site."""

from __future__ import annotations

import html
import re
import shutil
import sys
from pathlib import Path

from inject_antics import ANTICS_SWITCH

ROOT = Path(__file__).resolve().parent.parent


def parse_yaml(text: str):
    """Small YAML reader: nested dicts, lists of dicts, and scalars."""
    lines = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        lines.append((indent, raw.strip()))

    def scalar(value: str):
        if (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            return value[1:-1]
        return value

    def parse_block(index: int, indent: int):
        if index >= len(lines):
            return {}, index
        if lines[index][1].startswith("- "):
            items = []
            while index < len(lines) and lines[index][0] == indent and lines[index][1].startswith("- "):
                item_line = lines[index][1][2:]
                index += 1
                if ":" in item_line and not item_line.startswith(("http://", "https://")):
                    key, _, rest = item_line.partition(":")
                    child = {}
                    rest = rest.strip()
                    if rest:
                        child[key.strip()] = scalar(rest)
                    if index < len(lines) and lines[index][0] > indent:
                        nested, index = parse_block(index, lines[index][0])
                        if isinstance(nested, dict):
                            child.update(nested)
                        else:
                            raise SystemExit(f"expected a mapping under {key}")
                    items.append(child)
                else:
                    items.append(scalar(item_line))
            return items, index
        mapping = {}
        while index < len(lines) and lines[index][0] == indent:
            key, _, rest = lines[index][1].partition(":")
            key = key.strip()
            rest = rest.strip()
            index += 1
            if rest == "":
                if index < len(lines) and lines[index][0] > indent:
                    mapping[key], index = parse_block(index, lines[index][0])
                else:
                    mapping[key] = ""
            else:
                mapping[key] = scalar(rest)
        return mapping, index

    data, index = parse_block(0, lines[0][0] if lines else 0)
    if index != len(lines):
        raise SystemExit(f"schedule.yaml: stopped at {lines[index][1]}")
    return data


def episode_order(config_text: str) -> list[str]:
    names = []
    in_list = False
    for line in config_text.splitlines():
        if re.match(r"^episodes:\s*$", line):
            in_list = True
            continue
        if not in_list:
            continue
        if re.match(r"^\s*-\s+", line):
            names.append(line.split("-", 1)[1].strip())
            continue
        if line.strip() == "" or line.strip().startswith("#"):
            continue
        break
    return names


def front_matter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    block = text[3:end]
    data = {}
    for line in block.splitlines():
        if ":" not in line or line.startswith(" "):
            continue
        key, _, value = line.partition(":")
        data[key.strip()] = value.strip().strip("'\"")
    return data


def session_slug_order(sessions: list) -> list[str]:
    order = []
    for session in sessions:
        for part in str(session.get("slugs", "")).split(","):
            slug = part.strip()
            if slug and slug not in order:
                order.append(slug)
    return order


def lesson_rows(cut_first: dict, slug_order: list[str] | None = None) -> list[dict]:
    rows = []
    for config in sorted((ROOT / "lessons").glob("*/config.yaml")):
        slug = config.parent.name
        order = episode_order(config.read_text(encoding="utf-8"))
        title = ""
        for line in config.read_text(encoding="utf-8").splitlines():
            if line.startswith("title:"):
                title = line.split(":", 1)[1].strip().strip("'\"")
                break
        episodes = []
        for name in order:
            path = config.parent / "episodes" / name
            meta = front_matter(path)
            episodes.append(
                {
                    "file": name,
                    "stem": Path(name).stem,
                    "title": meta.get("title", Path(name).stem),
                    "teaching": meta.get("teaching", ""),
                    "exercises": meta.get("exercises", ""),
                    "cut": cut_first.get(slug) == name,
                }
            )
        rows.append({"slug": slug, "title": title, "episodes": episodes})
    if slug_order is None:
        return rows
    by_slug = {row["slug"]: row for row in rows}
    missing = [slug for slug in slug_order if slug not in by_slug]
    extra = [row["slug"] for row in rows if row["slug"] not in slug_order]
    if missing or extra:
        raise SystemExit(
            "lesson list does not match schedule.yaml sessions: "
            + ", ".join(missing + extra)
        )
    return [by_slug[slug] for slug in slug_order]


def link_text(text: str) -> str:
    parts = []
    position = 0
    for match in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", text):
        parts.append(html.escape(text[position : match.start()]))
        parts.append(
            f'<a href="{html.escape(match.group(2), quote=True)}">{html.escape(match.group(1))}</a>'
        )
        position = match.end()
    parts.append(html.escape(text[position:]))
    return "".join(parts)


def inline_from_raw(text: str) -> str:
    bits = text.split("`")
    out = []
    for index, bit in enumerate(bits):
        if index % 2 == 1:
            out.append("<code>" + html.escape(bit) + "</code>")
        else:
            out.append(link_text(bit))
    return "".join(out)


def markdown_to_html(text: str) -> str:
    lines = text.splitlines()
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            buff = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                buff.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>" + html.escape("\n".join(buff)) + "</code></pre>")
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            title = line[level:].strip()
            out.append(f"<h{level}>{inline_from_raw(title)}</h{level}>")
            i += 1
            continue
        if line.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline_from_raw(lines[i][2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        if not line.strip():
            i += 1
            continue
        buff = [line]
        i += 1
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "-", "```")):
            buff.append(lines[i])
            i += 1
        out.append("<p>" + inline_from_raw(" ".join(buff)) + "</p>")
    return "\n".join(out)


THEME_SCRIPT = """<script>
(function() {
  var saved = localStorage.getItem('supersurf-theme');
  if (saved === 'light' || saved === 'dark') {
    document.documentElement.setAttribute('data-theme', saved);
  }
  function isDark() {
    var cur = document.documentElement.getAttribute('data-theme');
    if (cur) return cur === 'dark';
    return !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  }
  function syncToggle() {
    var b = document.querySelector('.theme-toggle');
    if (b) b.setAttribute('aria-pressed', isDark() ? 'true' : 'false');
  }
  document.addEventListener('DOMContentLoaded', syncToggle);
  window.toggleTheme = function() {
    var cur = document.documentElement.getAttribute('data-theme');
    var darkMedia = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    var next = cur ? (cur === 'dark' ? 'light' : 'dark') : (darkMedia ? 'light' : 'dark');
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('supersurf-theme', next);
    syncToggle();
  };
})();
</script>"""


ANTICS_SNIPPET = (
    '<!-- Antics analytics (TurtleTech) -->\n'
    '<script defer src="https://antics-api.turtletech.us/antics.js" data-errors="true"></script>\n'
    '<script>window.antics=window.antics||{event:function(){}};'
    "document.addEventListener('click',function(e){var a=e.target.closest('a');"
    "if(a&&a.hostname&&a.hostname!==location.hostname)antics.event('Outbound Link',{url:a.href});});</script>"
)


def page(title: str, body: str, *, wide: bool = False, show_heading: bool = True) -> str:
    body = body.replace("<th>", '<th scope="col">')
    body = body.replace('<div class="table-wrap">', '<div class="table-wrap" tabindex="0" role="region" aria-label="Scrollable table">')
    wrap_cls = "wrap" if wide else "wrap wrap-narrow"
    heading_html = f"<h1>{html.escape(title)}</h1>\n" if show_heading else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} · supersurf</title>
<link rel="preload" href="/assets/fonts/AtkinsonHyperlegibleNext-Regular.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/fonts.css">
<link rel="stylesheet" href="/site.css">
{THEME_SCRIPT}
{ANTICS_SNIPPET}
</head>
<body>
<a class="skip-link" href="#main-content">Skip to main content</a>
<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="/">
      <img src="/logo.svg" id="supersurf-logo" alt="">
      <span>supersurf<span class="brand-sub">EESSI · EasyBuild · stackhands</span></span>
    </a>
    <nav class="topnav" aria-label="Primary">
      <a href="/">Home</a>
      <a href="/stackhands/">stackhands Lesson</a>
      <a href="/#why-stackhands">Compare</a>
      <a href="/#components">Tools</a>
      <a href="/#curriculum">Workshop</a>
      <a href="/setup.html">Setup</a>
      <a href="/commands.html">Commands</a>
      <a href="/instructors.html">Class plan</a>
      <button type="button" class="theme-toggle" onclick="toggleTheme()" aria-label="Dark theme" aria-pressed="false">Theme</button>
    </nav>
  </div>
</header>
<main class="{wrap_cls}" id="main-content">
{heading_html}{body}
<p class="copy-status" role="status" aria-live="polite" id="copy-status"></p>
<footer class="site-footer">
  <div class="footer-links">
    <a href="https://github.com/stackhands">stackhands on GitHub</a>
    <a href="https://eb-stack.rgoswami.me/">eb-stack docs</a>
    <a href="https://hpceb.rgoswami.me/">What EasyBuild Is Doing</a>
    <a href="https://scimap.rgoswami.me/stackhands">SciMap Stackhands</a>
    <a href="https://scimap.rgoswami.me/choose/">Package picker</a>
    <a href="https://rgoswami.me/">rgoswami.me</a>
    <a href="https://github.com/HaoZeke/supercomputing_eessi_workbench">Site source</a>
  </div>
  <p>Lesson text is CC-BY 4.0. Built from Carpentries Workbench sources across eight lessons (Parts I to IV). Analytics by <a href="https://antics.turtletech.us/">Antics</a> by <a href="https://turtletech.us/">TurtleTech ehf</a>. {ANTICS_SWITCH}</p>
</footer>
</main>
<script src="/copy-code.js" defer></script>
</body>
</html>
"""


def redirect_page(target: str, label: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="refresh" content="0; url={html.escape(target, quote=True)}">
<link rel="canonical" href="https://supersurf.rgoswami.me{html.escape(target, quote=True)}">
<title>Moved</title>
</head>
<body>
<p>This page moved to <a href="{html.escape(target, quote=True)}">{html.escape(label)}</a>.</p>
</body>
</html>
"""


def part_one_table(data: dict) -> str:
    rows = []
    end = 0
    for block in data["part_one"]:
        first, last = block["elapsed"].split("-")
        start_hour, start_minute = map(int, first.split(":"))
        end_hour, end_minute = map(int, last.split(":"))
        start = 60 * start_hour + start_minute
        finish = 60 * end_hour + end_minute
        minutes = int(block["minutes"])
        if start != end or finish - start != minutes or minutes <= 0:
            raise ValueError("Part I blocks must be contiguous and match their durations")
        end = finish
        rows.append(
            "<tr>"
            f"<td><code>{html.escape(block['elapsed'])}</code></td>"
            f"<td>{minutes}</td>"
            f"<td>{html.escape(block['topic'])}</td>"
            "</tr>"
        )
    if end != 240:
        raise ValueError("Part I must include exactly 240 minutes")
    return (
        '<h3 id="part-one">Part I: four-hour Introduction to HPC route</h3>'
        '<p>Elapsed times include the break. Use this route for a first cohort. '
        'The <a href="/instructors.html">class plan</a> gives the running order and the exercise checkpoints, and '
        'the <a href="/downloads/introduction-slides.zip">course slides</a> are in one ZIP.</p>'
        '<div class="table-wrap"><table><thead><tr><th>Elapsed</th><th>Minutes</th><th>Block</th></tr></thead>'
        '<tbody>' + "".join(rows) + '</tbody></table></div>'
    )


STACKHANDS_COMPONENTS = [
    (
        "eb-stack",
        "Rust",
        "Plan & Admit",
        "Solves EasyBuild dependency graphs, shards independent waves, gates parallel builds under a scratch inode budget, and maintains a signed RFC 9162 build and closure ledger.",
        "https://eb-stack.rgoswami.me/",
        "https://github.com/stackhands/eb-stack",
        "/stackhands/04-planning-and-pipelining-a-stack.html",
    ),
    (
        "eb-staged-rebuild",
        "Zig",
        "Atomic Swap",
        "Compiles rebuilt modules into a sibling staging prefix and cuts over with one atomic renameat2(RENAME_EXCHANGE) syscall so active jobs keep running.",
        "https://stackhands.github.io/eb-staged-rebuild/",
        "https://github.com/stackhands/eb-staged-rebuild",
        "/stackhands/05-safe-rebuilds-logs-and-provenance.html",
    ),
    (
        "eessi-arch-guard",
        "Zig",
        "Runtime Guard",
        "Checks that the loaded EESSI target matches the node's CPU and reloads it when it does not. With `--strict` it exits 78 when no build fits.",
        "https://stackhands.github.io/eessi-arch-guard/",
        "https://github.com/stackhands/eessi-arch-guard",
        "/stackhands/03-guarding-heterogeneous-jobs.html",
    ),
    (
        "eb-local",
        "Zig",
        "Overlays & Closures",
        "Installs deterministic per-architecture EasyBuild overlays over EESSI and promotes, exports, signs, verifies, relocates, or userns-execs module closures with eb-local closure.",
        "https://stackhands.github.io/eb-local/",
        "https://github.com/stackhands/eb-local",
        "/stackhands/02-user-builds-with-eb-local.html",
    ),
    (
        "eb-keep-logs",
        "Zig",
        "Diagnostics",
        "Captures ephemeral /tmp/eb-* build logs and command stdout/stderr on failure before Slurm reclaims scratch, then rotates retained log trees.",
        "https://stackhands.github.io/eb-keep-logs/",
        "https://github.com/stackhands/eb-keep-logs",
        "/stackhands/05-safe-rebuilds-logs-and-provenance.html",
    ),
    (
        "eb-pipeline",
        "Rust",
        "Site Runner",
        "Drives full site builds from one declarative site file, calling eb-stack, launching phases via srun, emitting JUnit (eb-junit), rfc9162-sidecar attestations, and ledger-backed closure publish/verify.",
        "https://stackhands.github.io/eb-pipeline/",
        "https://github.com/stackhands/eb-pipeline",
        "/stackhands/04-planning-and-pipelining-a-stack.html",
    ),
    (
        "easybuild-workflow-template",
        "Snakemake + Pixi",
        "DAG Template",
        "Content-addressed single-recipe EasyBuild workflows with a locked Pixi coordinator, smoke verification and optional closure export.",
        "https://stackhands.github.io/easybuild-workflow-template/",
        "https://github.com/stackhands/easybuild-workflow-template",
        "/stackhands/04-planning-and-pipelining-a-stack.html",
    ),
    (
        "rfc9162",
        "Rust",
        "Provenance",
        "Append-only RFC 9162 Merkle logs, C2SP tlog-tiles, Ed25519 signed checkpoints, single-file PackStore, and offline rfc9162-sidecar proofs.",
        "https://stackhands.github.io/rfc9162/",
        "https://github.com/stackhands/rfc9162",
        "/stackhands/05-safe-rebuilds-logs-and-provenance.html",
    ),
    (
        "zig-common",
        "Zig library",
        "Foundation",
        "Shared Linux syscall wrappers, checked atomic file I/O, and safe subprocess primitives underneath all four static Zig tools.",
        "https://stackhands.github.io/zig-common/",
        "https://github.com/stackhands/zig-common",
        "/stackhands/01-where-stock-tooling-stops.html",
    ),
]


def stackhands_cards_html() -> str:
    cards = []
    for name, lang, role, desc, docs_url, repo_url, ep_url in STACKHANDS_COMPONENTS:
        cards.append(
            '<article class="card">'
            f'<span class="card-tag">{html.escape(role)} · {html.escape(lang)}</span>'
            f'<h3><code>{html.escape(name)}</code></h3>'
            f'<p>{inline_from_raw(desc)}</p>'
            '<div class="card-links">'
            f'<a href="{html.escape(docs_url, quote=True)}">Docs</a>'
            f'<a href="{html.escape(ep_url, quote=True)}">Episode</a>'
            f'<a href="{html.escape(repo_url, quote=True)}">Source</a>'
            '</div>'
            '</article>'
        )
    return '<div class="card-grid">' + "".join(cards) + '</div>'


COMPARISON_HTML = """
<section id="why-stackhands">
  <h2>Where stock EasyBuild and EESSI stop</h2>
  <p>EESSI ships builds over CVMFS. EasyBuild builds one recipe at a time. Slurm runs the jobs. The table lists the places where I saw these stop short on a shared cluster, and the tool I wrote for each.</p>
  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th>Operational boundary</th>
          <th>Stock EasyBuild / EESSI / Slurm</th>
          <th>With stackhands</th>
          <th>Learn &amp; reference</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>Heterogeneous Slurm jobs</strong><br>(<code>zen2</code> login -&gt; <code>zen4</code> / GPU)</td>
          <td><code>sbatch</code> passes on the login node's <code>EESSI_*</code> variables, so a job runs code built for another CPU or crashes with <code>SIGILL</code>.</td>
          <td><code>eessi-arch-guard</code> checks the target in 2.1 ms per call on a <code>zen4</code> node when it is already right, and reloads EESSI when it is not. With <code>--strict</code> it exits 78 when the target cannot load.</td>
          <td><a href="/stackhands/03-guarding-heterogeneous-jobs.html">Episode 3</a> · <a href="https://stackhands.github.io/eessi-arch-guard/">docs</a></td>
        </tr>
        <tr>
          <td><strong>Rebuilding live modules</strong></td>
          <td><code>eb --rebuild</code> / <code>--force</code> deletes and overwrites files in place, causing <code>SIGBUS</code> or ABI mismatches in running jobs.</td>
          <td><code>eb-staged-rebuild</code> builds in a sibling prefix, swaps it in with one <code>renameat2(RENAME_EXCHANGE)</code> call, and swaps back with <code>eb-staged-rebuild rollback</code>.</td>
          <td><a href="/stackhands/05-safe-rebuilds-logs-and-provenance.html">Episode 5</a> · <a href="https://stackhands.github.io/eb-staged-rebuild/">docs</a></td>
        </tr>
        <tr>
          <td><strong>User &amp; project overlays</strong></td>
          <td>Ad-hoc <code>EESSI-extend</code> and <code>eb --prefix</code> mix microarchitectures and leak shell variables across sessions.</td>
          <td><code>eb-local</code> builds deterministic per-target overlays on top of EESSI 2026.06 with clean <code>eval "$(eb-local env)"</code> activation.</td>
          <td><a href="/stackhands/02-user-builds-with-eb-local.html">Episode 2</a> · <a href="https://stackhands.github.io/eb-local/">docs</a></td>
        </tr>
        <tr>
          <td><strong>Sharing &amp; relocating user builds</strong></td>
          <td>Copying prefixes with <code>tar</code> or <code>rsync</code> breaks ELF <code>DT_RUNPATH</code> entries, risks <code>.dynstr</code> corruption, exposes partial modules, and skips licence checks.</td>
          <td><code>eb-local closure</code> promotes into setgid group trees (<code>GroupLock</code>), exports signed/delta archives, enforces <code>SSHSIG</code> &amp; RFC 9162 trust gates, and falls back to <code>closure exec</code>.</td>
          <td><a href="/stackhands/06-sharing-and-relocating-closures.html">Episode 6</a> · <a href="https://stackhands.github.io/eb-local/reference/closure.html">docs</a></td>
        </tr>
        <tr>
          <td><strong>Large stack planning &amp; scratch quotas</strong></td>
          <td><code>eb --easystack</code> submits flat builds with no scratch inode admission gate, causing mid-wave <code>EDQUOT</code> failures.</td>
          <td><code>eb-stack</code> solves the full DAG, shards independent waves, and gates admission under an explicit <code>--inode-quota</code>.</td>
          <td><a href="/stackhands/04-planning-and-pipelining-a-stack.html">Episode 4</a> · <a href="https://eb-stack.rgoswami.me/">docs</a></td>
        </tr>
        <tr>
          <td><strong>Site orchestration &amp; CI reporting</strong></td>
          <td>Per-cluster Jenkins and shell scripts, each scraping logs and retrying in its own way.</td>
          <td><code>eb-pipeline</code> drives <code>eb-stack</code> and <code>srun</code> phases from one site file. Its companion <code>eb-junit</code> writes JUnit XML. <code>easybuild-workflow-template</code> adds a locked Snakemake and Pixi workflow for one recipe.</td>
          <td><a href="/stackhands/04-planning-and-pipelining-a-stack.html">Episode 4</a> · <a href="https://stackhands.github.io/eb-pipeline/">docs</a></td>
        </tr>
        <tr>
          <td><strong>Failed build diagnostics</strong></td>
          <td>EasyBuild writes logs under node-local <code>/tmp/eb-*</code> that disappear as soon as Slurm ends the allocation.</td>
          <td><code>eb-keep-logs</code> captures logs and full stdout/stderr on failure before exit and rotates retained log trees by age and byte budget.</td>
          <td><a href="/stackhands/05-safe-rebuilds-logs-and-provenance.html">Episode 5</a> · <a href="https://stackhands.github.io/eb-keep-logs/">docs</a></td>
        </tr>
        <tr>
          <td><strong>Tamper-evident provenance</strong></td>
          <td>Plain logs can be edited without a trace. Git uses many inodes. Trillian and Rekor need a running server.</td>
          <td><code>rfc9162</code> writes C2SP <code>tlog-tiles</code> + Ed25519 checkpoints in one <code>PackStore</code> file and exports offline JSON proofs verified by <code>rfc9162-sidecar verify-proof</code>.</td>
          <td><a href="/stackhands/05-safe-rebuilds-logs-and-provenance.html">Episode 5</a> · <a href="https://stackhands.github.io/rfc9162/">docs</a></td>
        </tr>
      </tbody>
    </table>
  </div>
  <div class="callout">
    <h3>When stock EasyBuild or EESSI alone is enough</h3>
    <p>Use a tool only for a problem you have. Stock EESSI and EasyBuild are enough when:</p>
    <ul>
      <li>Every login and compute node runs the same CPU microarchitecture with no mixed GPU partitions.</li>
      <li>You only load unmodified modules from <code>/cvmfs/software.eessi.io</code> and never build local overlays.</li>
      <li>You compile a single easyconfig once into a private directory while no live jobs read that prefix.</li>
      <li>No site audit requires signed, offline-verifiable build provenance.</li>
    </ul>
  </div>
</section>
"""


def render(out: Path) -> None:
    data = parse_yaml((ROOT / "schedule.yaml").read_text(encoding="utf-8"))
    part_one = part_one_table(data)
    cut = data.get("cut_first") or {}
    sessions = data["sessions"]
    lessons = lesson_rows(cut, session_slug_order(sessions))
    by_slug = {row["slug"]: row for row in lessons}

    session_rows = []
    for session in sessions:
        slugs = [part.strip() for part in session["slugs"].split(",")]
        links = ", ".join(
            f'<a href="/{html.escape(slug)}/">{html.escape(by_slug[slug]["title"])}</a>'
            for slug in slugs
        )
        session_rows.append(
            "<tr>"
            f"<td><strong>{html.escape(session['title'])}</strong></td>"
            f"<td>{html.escape(str(session['hours']))} h</td>"
            f"<td>{html.escape(session['focus'])}</td>"
            f"<td>{links}</td>"
            "</tr>"
        )

    episode_sections = []
    for row in lessons:
        body = []
        total_min = 0
        for episode in row["episodes"]:
            mark = " (cut first)" if episode["cut"] else ""
            css = ' class="cut"' if episode["cut"] else ""
            href = f"/{row['slug']}/{episode['stem']}.html"
            for field in ("teaching", "exercises"):
                if str(episode[field]).isdigit():
                    total_min += int(episode[field])
            body.append(
                f"<tr{css}>"
                f'<td><a href="{html.escape(href, quote=True)}">{html.escape(episode["title"])}</a>{html.escape(mark)}</td>'
                f"<td>{html.escape(episode['teaching'])}</td>"
                f"<td>{html.escape(episode['exercises'])}</td>"
                "</tr>"
            )
        is_open = " open" if row["slug"] in {"stackhands", "eessi"} else ""
        episode_sections.append(
            f'<details class="lesson-details"{is_open}>'
            f'<summary><span><a href="/{html.escape(row["slug"])}/">{html.escape(row["title"])}</a></span>'
            f'<span>{len(row["episodes"])} episodes · {total_min} min</span></summary>'
            '<div class="table-wrap"><table><thead><tr><th>Episode</th><th>Teaching (min)</th><th>Exercises (min)</th></tr></thead>'
            "<tbody>"
            + "".join(body)
            + "</tbody></table></div></details>"
        )

    profiles = markdown_to_html((ROOT / "site_src" / "learner-profiles.md").read_text(encoding="utf-8"))
    profiles = re.sub(r"^<h1>.*?</h1>\n?", "", profiles, count=1)
    profiles = re.sub(r"<(/?)h2>", r"<\1h3>", profiles)

    home_body = f"""
<section class="hero">
  <p class="hero-eyebrow">Supercomputing with EESSI &amp; stackhands · supersurf.rgoswami.me</p>
  <h1>Run software from EESSI on a Slurm cluster, and build what it lacks.</h1>
  <p class="hero-lead">Eight lessons in four parts. Parts I to III start at a first login and end with the performance analysis lesson. Part IV covers the nine stackhands tools I wrote for the places where stock EasyBuild and EESSI stop on clusters with mixed CPU types.</p>
  <div class="cta-row">
    <a class="btn btn-primary" href="/stackhands/">Part IV: stackhands</a>
    <a class="btn btn-secondary" href="#why-stackhands">Compared with stock tools</a>
    <a class="btn btn-secondary" href="/eessi/">Part I: software from EESSI</a>
    <a class="btn btn-secondary" href="/commands.html">Commands to copy</a>
  </div>
  <div class="pills">
    <span>9 stackhands tools</span>
    <span>8 lessons</span>
    <span>Signed relocatable closures</span>
    <span>Rebuilds swapped in with <code>renameat2</code></span>
    <span>Offline RFC 9162 proofs</span>
  </div>
</section>

<div class="metrics-strip">
  <div class="metric">
    <p class="metric-val">2.1 ms</p>
    <p class="metric-label">One <code>eessi-arch-guard --shell</code> call on a <code>zen4</code> node when the target is already right. A <code>module reload</code> took 1127 ms.</p>
  </div>
  <div class="metric">
    <p class="metric-val">exit 78</p>
    <p class="metric-label">With <code>--strict</code>, <code>eessi-arch-guard</code> exits 78 when EESSI has no build for the node's CPU.</p>
  </div>
  <div class="metric">
    <p class="metric-val">renameat2</p>
    <p class="metric-label"><code>eb-staged-rebuild</code> swaps the new tree in with one <code>renameat2</code> call and swaps it back the same way.</p>
  </div>
  <div class="metric">
    <p class="metric-val">1 PackStore</p>
    <p class="metric-label"><code>rfc9162</code> keeps its tiles and signed checkpoints in one file, and its proofs check offline.</p>
  </div>
</div>

<section id="start-by-role">
  <h2>Choose your starting path</h2>
  <div class="card-grid">
    <article class="card">
      <span class="card-tag">Researcher</span>
      <h3>Extending EESSI for a lab or project</h3>
      <p>Keep EESSI 2026.06 as the base. Build what it lacks into per-architecture overlays with <code>eb-local</code>. Share those builds with <code>eb-local closure</code>. Check the CPU target inside jobs with <code>eessi-arch-guard</code>.</p>
      <div class="card-links">
        <a href="/stackhands/02-user-builds-with-eb-local.html">Overlay guide</a>
        <a href="/stackhands/06-sharing-and-relocating-closures.html">Relocatable closures</a>
        <a href="/stackhands/03-guarding-heterogeneous-jobs.html">Arch guard</a>
      </div>
    </article>
    <article class="card">
      <span class="card-tag">Site Operator / RSE</span>
      <h3>Operating a shared multi-arch stack</h3>
      <p>Solve and shard easystacks under scratch inode budgets with <code>eb-stack</code> and <code>eb-pipeline</code>, rebuild live trees safely with <code>eb-staged-rebuild</code>, keep failure logs, and sign provenance with <code>rfc9162</code>.</p>
      <div class="card-links">
        <a href="/stackhands/04-planning-and-pipelining-a-stack.html">Planning &amp; CI</a>
        <a href="/stackhands/05-safe-rebuilds-logs-and-provenance.html">Swaps &amp; proofs</a>
      </div>
    </article>
    <article class="card">
      <span class="card-tag">Workshop Learner</span>
      <h3>First Slurm job &amp; EESSI modules (Parts I-III)</h3>
      <p>Start in Open OnDemand with your course account, load Python from EESSI 2025.06, submit <code>--partition=rome</code> jobs, move data across filesystems, and profile hybrid MPI/OpenMP scaling.</p>
      <div class="card-links">
        <a href="#part-one">Part I route</a>
        <a href="/setup.html">Browser setup</a>
        <a href="/commands.html">Copy commands</a>
      </div>
    </article>
  </div>
</section>

{COMPARISON_HTML}

<section id="architecture">
  <h2>Where each tool sits</h2>
  <figure class="arch-figure">
    <img class="arch-light" src="/stackhands-arch.svg" alt="Four-layer stackhands architecture over EasyBuild, EESSI, Lmod, and Slurm">
    <img class="arch-dark" src="/stackhands-arch-dark.svg" alt="Four-layer stackhands architecture over EasyBuild, EESSI, Lmod, and Slurm">
    <figcaption>Each tool works on its own. <code>eb-stack</code> plans and shards the builds. <code>eb-pipeline</code> or <code>easybuild-workflow-template</code> runs them. <code>eb-local</code> builds overlays. <code>eessi-arch-guard</code> and <code>eb-staged-rebuild</code> run at job time and at rebuild time, next to <code>eb-keep-logs</code>. <code>zig-common</code> is the shared Zig library. <code>rfc9162</code> writes the signed log.</figcaption>
  </figure>
</section>

<section id="components">
  <h2>The nine tools</h2>
  <p>Each card links to the tool's docs and source, and to the episode that uses it. How EasyBuild itself builds a module is in the companion book <a href="https://hpceb.rgoswami.me/">What EasyBuild Is Doing</a>.</p>
  {stackhands_cards_html()}
</section>

<section id="curriculum">
  <h2>Four parts, eight lessons</h2>
  <p>Every lesson lives at <code>https://supersurf.rgoswami.me/&lt;slug&gt;/</code>. Parts I to III go from a first job to hybrid MPI and OpenMP performance. Part IV covers stackhands. Rows marked "(cut first)" drop first when a live session runs short.</p>
  <div class="table-wrap">
    <table>
      <thead><tr><th>Session</th><th>Length</th><th>Focus</th><th>Lessons</th></tr></thead>
      <tbody>
        {''.join(session_rows)}
      </tbody>
    </table>
  </div>
  {part_one}
  <h3>Complete lesson episode estimates</h3>
  <p>Expand any lesson below for per-episode teaching and exercise timings, or browse <a href="/commands.html">all copyable lesson command blocks</a>.</p>
  {''.join(episode_sections)}
</section>

<section id="who">
  <h2>Who these materials are for</h2>
  {profiles}
</section>

<section id="source">
  <h2>Source &amp; attribution</h2>
  <p>The introductory course text derives from <a href="https://github.com/sara-nl/introduction-to-supercomputing">sara-nl/introduction-to-supercomputing</a> and Rohit Goswami's fork <a href="https://github.com/HaoZeke/introduction-to-supercomputing">HaoZeke/introduction-to-supercomputing</a> (deck branches <code>fix/slides-fundamentals-source</code>, <code>fix/slides-fs-source</code>, <code>fix/slides-qcg-source</code>, <code>fix/slides-performance-source</code>, <code>feat/workflow-alternatives</code>, <code>feat/data-movement-deck</code>, and <code>src/eessi-notes</code>).</p>
  <p>Fundamentals vendors <a href="https://github.com/carpentries-incubator/hpc-intro">carpentries-incubator/hpc-intro</a> at <code>7081080674aceeb0a4bc57b9348da22d876af802</code> (CC-BY 4.0, Copyright (c) The Carpentries; authors in <code>lessons/fundamentals/AUTHORS</code>). The hybrid MPI and OpenMP lesson is adapted from Introducción a la Supercomputación by José Luis Bosque, Borja Pérez, Ramón Beivide, and Carmen Martínez, Universidad de Cantabria, by the EuroCC NL team at SURF.</p>
</section>
"""

    home = page(data["title"], home_body, wide=True, show_heading=False)
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(home, encoding="utf-8")
    shutil.copyfile(ROOT / "site_assets" / "site.css", out / "site.css")
    shutil.copyfile(ROOT / "site_assets" / "copy-code.js", out / "copy-code.js")
    shutil.copyfile(ROOT / "site_assets" / "stackhands-arch.svg", out / "stackhands-arch.svg")
    shutil.copyfile(ROOT / "site_assets" / "stackhands-arch-dark.svg", out / "stackhands-arch-dark.svg")
    (out / "404.html").write_text(
        page("Page not found", '<p>This file is not available. Return to the <a href="/">supersurf homepage</a>.</p>'),
        encoding="utf-8",
    )
    (out / "setup.html").write_text(
        page(
            "Setup",
            markdown_to_html((ROOT / "site_src" / "setup.md").read_text(encoding="utf-8")).replace("<h1>Setup</h1>\n", "", 1),
        ),
        encoding="utf-8",
    )
    (out / "fundamentals").mkdir(exist_ok=True)
    (out / "fundamentals" / "setup.html").write_text(redirect_page("/setup.html", "Course setup"), encoding="utf-8")
    (out / "instructors.html").write_text(
        page(
            "Instructors",
            markdown_to_html((ROOT / "site_src" / "instructors.md").read_text(encoding="utf-8")).replace("<h1>Instructors</h1>\n", "", 1),
        ),
        encoding="utf-8",
    )
    from command_index import render_commands
    render_commands(out, page, markdown_to_html, lessons)
    shutil.copytree(ROOT / "site_assets" / "downloads", out / "downloads", dirs_exist_ok=True)
    shutil.copyfile(ROOT / "site_assets" / "assets" / "logo.svg", out / "logo.svg")

    for name, target in (data.get("redirects") or {}).items():
        label = target.strip("/") or "home"
        (out / f"{name}.html").write_text(redirect_page(target, label), encoding="utf-8")

    both = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>File systems and moving data</title>
</head>
<body>
<p>This page was one episode. It is now two lessons.</p>
<ul>
<li><a href="/filesystems/">File systems</a></li>
<li><a href="/data-movement/">Moving data</a></li>
</ul>
</body>
</html>
"""
    (out / "filesystems-and-data.html").write_text(both, encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: schedule.py OUT_DIR", file=sys.stderr)
        return 2
    render(Path(argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
