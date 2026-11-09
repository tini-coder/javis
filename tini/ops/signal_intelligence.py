"""Local-first Signal Intelligence domain helpers.

Connectors write canonical observations here; the dashboard only reads the
safe, explainable records exposed by these functions.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import threading
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from tini import tenancy

RUN_STATUSES = {"QUEUED", "RUNNING", "COMPLETED", "PARTIAL", "FAILED"}
ACCESS_STATES = {"available", "restricted", "deleted", "unavailable"}
INTENT_STATES = ("awareness", "problem", "research", "comparison", "evaluation", "purchase", "post_purchase")
_ACTIVE_RUNS: set[str] = set()
_ACTIVE_RUNS_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _json(value: Any, default: Any) -> str:
    try:
        return json.dumps(value if value is not None else default, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        return json.dumps(default, ensure_ascii=False)


def _decode(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def _slug(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


def signal_fingerprint(signal: dict[str, Any]) -> str:
    """Return a stable duplicate key without embedding source content in IDs."""
    identity = signal.get("source_id") or signal.get("canonical_url") or signal.get("content_excerpt") or signal.get("title")
    raw = "|".join((_slug(str(signal.get("source") or "")), _slug(str(identity or ""))))
    if not raw.strip("|"):
        raise ValueError("signal needs a source and source_id, canonical_url, or content_excerpt")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _public_source_result(result: dict[str, Any]) -> dict[str, Any]:
    """Keep source status useful while dropping provider payloads and secrets."""
    return {
        "source": str(result.get("source") or "unknown"),
        "status": str(result.get("status") or "pending").lower(),
        "count": int(result.get("count") or 0),
        "message": str(result.get("message") or "")[:240],
    }


def validate_query(query: str, mode: str = "research") -> str:
    value = re.sub(r"\s+", " ", str(query or "")).strip()
    if mode == "discover":
        return value[:200]
    if len(value) < 2:
        raise ValueError("query must contain at least 2 characters")
    if len(value) > 200:
        raise ValueError("query must be 200 characters or fewer")
    return value


def create_research_run(conn: sqlite3.Connection, query: str, sources: list[str] | None = None, *, mode: str = "research", region: str = "vietnam", category: str = "all", recency_window: str = "30d") -> tuple[dict[str, Any], bool]:
    mode = str(mode or "research").strip().lower()
    if mode not in {"research", "discover"}:
        raise ValueError("mode must be research or discover")
    normalized = validate_query(query, mode)
    requested = sorted({str(source).strip().lower() for source in (sources or []) if str(source).strip()})
    if mode == "discover" and not requested:
        raise ValueError("discover mode requires at least one source")
    requested = requested or ["youtube"]
    active = conn.execute(
        "SELECT * FROM signal_research_runs WHERE mode = ? AND query = ? AND region = ? AND category = ? AND status IN ('QUEUED', 'RUNNING') ORDER BY created_at DESC LIMIT 1",
        (mode, normalized, region, category),
    ).fetchone()
    if active:
        return research_run_payload(active), False
    run_id = f"run-{uuid.uuid4().hex[:12]}"
    source_results = {source: {"source": source, "status": "pending", "count": 0, "message": ""} for source in requested}
    now = _now()
    conn.execute(
        "INSERT INTO signal_research_runs (id, query, mode, region, category, recency_window, status, requested_sources, source_results, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'QUEUED', ?, ?, ?, ?)",
        (run_id, normalized, mode, str(region or "global")[:80], str(category or "all")[:120], str(recency_window or "30d")[:40], _json(requested, []), _json(source_results, {}), now, now),
    )
    conn.commit()
    return research_run_payload(conn.execute("SELECT * FROM signal_research_runs WHERE id = ?", (run_id,)).fetchone()), True


def research_run_payload(row: sqlite3.Row | dict[str, Any] | None) -> dict[str, Any]:
    if row is None:
        return {}
    item = dict(row)
    item["requested_sources"] = _decode(item.get("requested_sources"), [])
    source_results = _decode(item.get("source_results"), {})
    item["source_results"] = [_public_source_result(value) for value in source_results.values()]
    return item


def get_latest_run(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM signal_research_runs ORDER BY updated_at DESC, created_at DESC LIMIT 1").fetchone()
    return research_run_payload(row) if row else None


def get_run(conn: sqlite3.Connection, run_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM signal_research_runs WHERE id = ?", (run_id,)).fetchone()
    return research_run_payload(row) if row else None


def update_run(conn: sqlite3.Connection, run_id: str, status: str, source_results: dict[str, Any] | None = None, error_message: str = "") -> dict[str, Any]:
    normalized = str(status or "").upper()
    if normalized not in RUN_STATUSES:
        raise ValueError(f"unsupported run status: {status}")
    current = conn.execute("SELECT source_results FROM signal_research_runs WHERE id = ?", (run_id,)).fetchone()
    if current is None:
        raise ValueError("research run not found")
    merged = _decode(current[0], {})
    for source, result in (source_results or {}).items():
        merged[str(source)] = _public_source_result({"source": source, **(result or {})})
    now = _now()
    conn.execute(
        "UPDATE signal_research_runs SET status = ?, source_results = ?, error_message = ?, started_at = COALESCE(started_at, ?), completed_at = ?, updated_at = ? WHERE id = ?",
        (normalized, _json(merged, {}), str(error_message or "")[:240], now if normalized == "RUNNING" else None, now if normalized in {"COMPLETED", "PARTIAL", "FAILED"} else None, now, run_id),
    )
    conn.commit()
    return get_run(conn, run_id) or {}


def add_raw_signal(conn: sqlite3.Connection, run_id: str, signal: dict[str, Any]) -> tuple[str, bool]:
    if not conn.execute("SELECT 1 FROM signal_research_runs WHERE id = ?", (run_id,)).fetchone():
        raise ValueError("research run not found")
    source = str(signal.get("source") or "").strip().lower()
    if not source:
        raise ValueError("signal source is required")
    access_state = str(signal.get("access_state") or "available").lower()
    if access_state not in ACCESS_STATES:
        raise ValueError("unsupported signal access state")
    fingerprint = signal_fingerprint(signal)
    existing = conn.execute("SELECT id FROM signal_raw_signals WHERE run_id = ? AND fingerprint = ?", (run_id, fingerprint)).fetchone()
    if existing:
        return str(existing[0]), False
    signal_id = f"signal-{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO signal_raw_signals (id, run_id, source, source_id, canonical_url, title, content_excerpt, published_at, collected_at, access_state, fingerprint) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (signal_id, run_id, source, str(signal.get("source_id") or ""), str(signal.get("canonical_url") or ""), str(signal.get("title") or "")[:300], str(signal.get("content_excerpt") or "")[:1000] if access_state == "available" else "", signal.get("published_at"), str(signal.get("collected_at") or _now()), access_state, fingerprint),
    )
    conn.commit()
    return signal_id, True


def upsert_cluster(conn: sqlite3.Connection, run_id: str, cluster: dict[str, Any]) -> str:
    cluster_id = str(cluster.get("id") or f"cluster-{uuid.uuid4().hex[:12]}")
    intent = {state: int((cluster.get("intent_breakdown") or {}).get(state, 0) or 0) for state in INTENT_STATES}
    conn.execute(
        """INSERT INTO signal_clusters
        (id, run_id, topic, audience, category, what_summary, why_summary, intent_breakdown,
         trend_state, trend_window, trend_change, evidence_count, first_seen_at, last_seen_at,
         confidence, confidence_rationale, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET topic=excluded.topic, audience=excluded.audience,
        category=excluded.category, what_summary=excluded.what_summary, why_summary=excluded.why_summary,
        intent_breakdown=excluded.intent_breakdown, trend_state=excluded.trend_state,
        trend_window=excluded.trend_window, trend_change=excluded.trend_change,
        evidence_count=excluded.evidence_count, last_seen_at=excluded.last_seen_at,
        confidence=excluded.confidence, confidence_rationale=excluded.confidence_rationale,
        status=excluded.status""",
        (cluster_id, run_id, str(cluster.get("topic") or "Untitled")[:200], str(cluster.get("audience") or "")[:200], str(cluster.get("category") or "")[:120], str(cluster.get("what_summary") or "")[:500], str(cluster.get("why_summary") or "")[:500], _json(intent, {}), str(cluster.get("trend_state") or "STABLE").upper(), str(cluster.get("trend_window") or "")[:80], float(cluster.get("trend_change") or 0), int(cluster.get("evidence_count") or 0), cluster.get("first_seen_at"), cluster.get("last_seen_at"), max(0, min(100, float(cluster.get("confidence") or 0))), str(cluster.get("confidence_rationale") or "")[:500], str(cluster.get("status") or "ACTIVE").upper()),
    )
    conn.commit()
    return cluster_id


def add_opportunity(conn: sqlite3.Connection, cluster_id: str, opportunity: dict[str, Any]) -> str:
    opportunity_id = str(opportunity.get("id") or f"opportunity-{uuid.uuid4().hex[:12]}")
    values = [max(0, min(100, float(opportunity.get(name) or 0))) for name in ("demand_score", "intent_score", "trend_score", "competition_score", "monetization_score", "opportunity_score", "confidence")]
    conn.execute(
        "INSERT INTO signal_opportunities (id, cluster_id, demand_score, intent_score, trend_score, competition_score, monetization_score, opportunity_score, confidence, recommended_action, action_rationale) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (opportunity_id, cluster_id, *values, str(opportunity.get("recommended_action") or "")[:240], str(opportunity.get("action_rationale") or "")[:500]),
    )
    conn.commit()
    return opportunity_id


def get_overview(conn: sqlite3.Connection, run_id: str | None = None) -> dict[str, Any]:
    run = get_run(conn, run_id) if run_id else get_latest_run(conn)
    if not run:
        return {"run": None, "metrics": {"signals": 0, "clusters": 0, "high_intent": 0, "opportunities": 0}, "opportunities": []}
    rid = run["id"]
    metrics = {
        "signals": conn.execute("SELECT COUNT(*) FROM signal_raw_signals WHERE run_id = ?", (rid,)).fetchone()[0],
        "clusters": conn.execute("SELECT COUNT(*) FROM signal_clusters WHERE run_id = ?", (rid,)).fetchone()[0],
        "high_intent": conn.execute("SELECT COALESCE(SUM(CAST(json_extract(intent_breakdown, '$.purchase') AS INTEGER) + CAST(json_extract(intent_breakdown, '$.evaluation') AS INTEGER)), 0) FROM signal_clusters WHERE run_id = ?", (rid,)).fetchone()[0],
        "opportunities": conn.execute("SELECT COUNT(*) FROM signal_opportunities o JOIN signal_clusters c ON c.id = o.cluster_id WHERE c.run_id = ?", (rid,)).fetchone()[0],
    }
    rows = conn.execute("""SELECT c.*, o.id AS opportunity_id, o.demand_score, o.intent_score,
        o.trend_score, o.competition_score, o.monetization_score, o.opportunity_score,
        o.confidence AS opportunity_confidence, o.recommended_action, o.action_rationale
        FROM signal_clusters c LEFT JOIN signal_opportunities o ON o.cluster_id = c.id
        WHERE c.run_id = ? ORDER BY COALESCE(o.opportunity_score, 0) DESC, c.confidence DESC""", (rid,)).fetchall()
    opportunities = []
    for row in rows:
        item = dict(row)
        item["intent_breakdown"] = _decode(item.get("intent_breakdown"), {})
        opportunities.append(item)
    return {"run": run, "metrics": {key: int(value or 0) for key, value in metrics.items()}, "opportunities": opportunities}


def get_cluster(conn: sqlite3.Connection, cluster_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM signal_clusters WHERE id = ?", (cluster_id,)).fetchone()
    if row is None:
        return None
    cluster = dict(row)
    cluster["intent_breakdown"] = _decode(cluster.get("intent_breakdown"), {})
    cluster["opportunities"] = [dict(item) for item in conn.execute(
        "SELECT * FROM signal_opportunities WHERE cluster_id = ? ORDER BY opportunity_score DESC",
        (cluster_id,),
    ).fetchall()]
    cluster["product_matches"] = [dict(item) for item in conn.execute(
        """SELECT p.* FROM signal_product_matches p
        JOIN signal_opportunities o ON o.id = p.opportunity_id
        WHERE o.cluster_id = ? ORDER BY p.product_name""",
        (cluster_id,),
    ).fetchall()]
    cluster["evidence"] = [
        {key: value for key, value in dict(item).items() if key != "excerpt" or dict(item).get("access_state") == "available"}
        for item in conn.execute(
            "SELECT id, source, source_reference, excerpt, published_at, collected_at, relationship, access_state FROM signal_evidence WHERE cluster_id = ? ORDER BY collected_at DESC",
            (cluster_id,),
        ).fetchall()
    ]
    return cluster


def save_content_opportunity(conn: sqlite3.Connection, cluster_id: str, opportunity_id: str, suggested_angle: str, notes: str = "") -> str:
    angle = str(suggested_angle or "").strip()
    if not angle:
        raise ValueError("suggested_angle is required")
    row = conn.execute("SELECT topic, audience, why_summary, last_seen_at FROM signal_clusters WHERE id = ?", (cluster_id,)).fetchone()
    if row is None:
        raise ValueError("cluster not found")
    if not conn.execute("SELECT 1 FROM signal_opportunities WHERE id = ? AND cluster_id = ?", (opportunity_id, cluster_id)).fetchone():
        raise ValueError("opportunity not found")
    existing = conn.execute("SELECT id FROM signal_content_opportunities WHERE opportunity_id = ? AND suggested_angle = ?", (opportunity_id, angle)).fetchone()
    if existing:
        return str(existing[0])
    content_id = f"content-{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO signal_content_opportunities (id, opportunity_id, cluster_id, audience, problem, suggested_angle, evidence_summary, source_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (content_id, opportunity_id, cluster_id, row[1] or "", row[2] or row[0], angle, notes[:500], row[3] or ""),
    )
    conn.commit()
    return content_id


def add_product_match(conn: sqlite3.Connection, opportunity_id: str, product: dict[str, Any]) -> str:
    name = str(product.get("product_name") or "").strip()
    if not name:
        raise ValueError("product_name is required")
    if not conn.execute("SELECT 1 FROM signal_opportunities WHERE id = ?", (opportunity_id,)).fetchone():
        raise ValueError("opportunity not found")
    state = str(product.get("verification_state") or "unverified").lower()
    if state not in {"verified", "unverified", "unavailable"}:
        raise ValueError("unsupported product verification state")
    match_id = f"product-{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO signal_product_matches (id, opportunity_id, product_name, category, match_rationale, program_reference, verification_state, checked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (match_id, opportunity_id, name[:200], str(product.get("category") or "")[:120], str(product.get("match_rationale") or "")[:500], str(product.get("program_reference") or "")[:300], state, _now()),
    )
    conn.commit()
    return match_id


def handoff_to_crm(conn: sqlite3.Connection, opportunity_id: str) -> dict[str, Any]:
    existing = conn.execute("SELECT id, target_lead_id FROM signal_crm_handoffs WHERE opportunity_id = ?", (opportunity_id,)).fetchone()
    if existing:
        return {"handoff_id": existing[0], "lead_id": existing[1], "created": False}
    row = conn.execute("""SELECT o.id, o.cluster_id, o.intent_score, o.confidence, o.action_rationale,
        c.topic, c.audience, c.what_summary FROM signal_opportunities o
        JOIN signal_clusters c ON c.id = o.cluster_id WHERE o.id = ?""", (opportunity_id,)).fetchone()
    if row is None:
        raise ValueError("opportunity not found")
    if float(row[2] or 0) < 70 or float(row[3] or 0) < 60:
        raise ValueError("opportunity does not meet the CRM handoff threshold")
    conn.execute(
        "INSERT OR IGNORE INTO social_channels (id, name, icon, description, status) VALUES ('signal', 'Signal Intelligence', 'radar', 'Research opportunity handoffs', 'ACTIVE')"
    )
    cursor = conn.execute(
        "INSERT INTO social_leads (channel_id, author_name, content_snippet, ai_reason, intent_score, intent_level, status, source_verified) VALUES ('signal', ?, ?, ?, ?, 'HIGH', 'NEW', 1)",
        (row[6] or "Research opportunity", row[5], row[4] or "Evidence-backed Signal Intelligence opportunity" , int(row[2] or 0)),
    )
    handoff_id = f"handoff-{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO signal_crm_handoffs (id, opportunity_id, cluster_id, target_lead_id, eligibility_reason) VALUES (?, ?, ?, ?, ?)",
        (handoff_id, opportunity_id, row[1], cursor.lastrowid, "Intent and confidence thresholds met"),
    )
    conn.commit()
    return {"handoff_id": handoff_id, "lead_id": cursor.lastrowid, "created": True}


def _research_intent(text: str) -> str:
    lowered = text.casefold()
    if any(word in lowered for word in ("buy", "price", "cost", "pricing", "purchase", "mua", "giá")):
        return "purchase"
    if any(word in lowered for word in ("best", "alternative", "compare", "vs", "so sánh")):
        return "comparison"
    if any(word in lowered for word in ("recommend", "looking for", "need", "tìm", "cần")):
        return "research"
    return "awareness"


def _youtube_signals(query: str) -> list[dict[str, Any]]:
    from tini.tools.youtube import fetch_all_comments

    comments = fetch_all_comments(os.environ)
    terms = [term for term in re.findall(r"[\wÀ-ỹ]+", query.casefold()) if len(term) > 2]
    matched = []
    for comment in comments:
        text = f"{comment.get('video_title', '')} {comment.get('text', '')}"
        lowered = text.casefold()
        if terms and not all(term in lowered for term in terms):
            continue
        matched.append({
            "source": "youtube",
            "source_id": comment.get("comment_id") or comment.get("video_id"),
            "canonical_url": f"https://www.youtube.com/watch?v={comment.get('video_id', '')}" if comment.get("video_id") else "",
            "title": comment.get("video_title") or "YouTube comment",
            "content_excerpt": comment.get("text") or "",
            "published_at": comment.get("published_at"),
            "collected_at": _now(),
        })
    return matched[:200]


def _youtube_discovery_signals(category: str, region: str = "global", limit: int = 10) -> list[dict[str, Any]]:
    """Use Agent Reach's configured YouTube backend to discover public videos.

    `agent-reach doctor` currently routes YouTube through yt-dlp. Keep the
    subprocess boundary small and return only public metadata as RawSignals.
    """
    search_term = str(category or "software tools").strip() or "software tools"
    if region and region != "global":
        search_term = f"{search_term} {region.replace('-', ' ')}"
    result = subprocess.run(
        ["yt-dlp", "--dump-json", "--flat-playlist", "--no-warnings", f"ytsearch{max(1, min(limit, 25))}:{search_term}"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or "YouTube discovery failed").strip()[:240])
    signals = []
    for line in result.stdout.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        video_id = str(item.get("id") or "").strip()
        if not video_id:
            continue
        signals.append({
            "source": "youtube",
            "source_id": video_id,
            "canonical_url": f"https://www.youtube.com/watch?v={video_id}",
            "title": item.get("title") or search_term,
            "content_excerpt": item.get("description") or item.get("title") or search_term,
            "collected_at": _now(),
        })
    return signals


def _youtube_trending_signals(region: str = "global", limit: int = 10) -> list[dict[str, Any]]:
    """Collect public metadata from YouTube's Trending feed when available."""
    result = subprocess.run(
        ["yt-dlp", "--dump-json", "--flat-playlist", "--no-warnings", "https://www.youtube.com/feed/trending"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or "YouTube Trending discovery failed").strip()[:240])
    signals = []
    for line in result.stdout.splitlines()[:max(1, min(limit, 25))]:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        video_id = str(item.get("id") or "").strip()
        if not video_id:
            continue
        signals.append({
            "source": "youtube_trending",
            "source_id": video_id,
            "canonical_url": f"https://www.youtube.com/watch?v={video_id}",
            "title": item.get("title") or "YouTube Trending video",
            "content_excerpt": item.get("description") or item.get("title") or "",
            "collected_at": _now(),
        })
    return signals


def _google_trends_signals(query: str, region: str = "vietnam", limit: int = 25) -> list[dict[str, Any]]:
    """Read public Google Trends RSS data without claiming search-volume scores."""
    geo = "VN" if str(region or "").casefold() == "vietnam" else str(region or "US").upper()[:8]
    request = Request(
        "https://trends.google.com/trending/rss?" + urlencode({"geo": geo}),
        headers={"User-Agent": "tini-signal-intelligence/1.0"},
    )
    with urlopen(request, timeout=20) as response:
        root = ElementTree.fromstring(response.read())
    terms = [term for term in re.findall(r"[\\wÀ-ỹ]+", str(query or "").casefold()) if len(term) > 2]
    signals = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        description = (item.findtext("description") or "").strip()
        text = f"{title} {description}".strip()
        if terms and not all(term in text.casefold() for term in terms):
            continue
        link = (item.findtext("link") or "").strip()
        signals.append({
            "source": "trends",
            "source_id": link or title,
            "canonical_url": link,
            "title": title or "Google Trends topic",
            "content_excerpt": description or title,
            "published_at": item.findtext("pubDate"),
            "collected_at": _now(),
        })
        if len(signals) >= max(1, min(limit, 100)):
            break
    return signals


def _opencli_social_signals(platform: str, query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Use Agent Reach's OpenCLI backend for logged-in public social search."""
    if platform not in {"reddit", "facebook"}:
        raise ValueError(f"unsupported OpenCLI platform: {platform}")
    result = subprocess.run(
        ["opencli", platform, "search", query, "-f", "json"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or f"{platform} OpenCLI search failed").strip()[:240])
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{platform} OpenCLI returned non-JSON output") from exc
    if isinstance(payload, dict):
        items = payload.get("results") or payload.get("items") or payload.get("data") or []
    else:
        items = payload
    if not isinstance(items, list):
        items = []
    signals = []
    for item in items[:max(1, min(limit, 25))]:
        if not isinstance(item, dict):
            continue
        source_id = str(item.get("id") or item.get("post_id") or item.get("url") or "").strip()
        text = str(item.get("text") or item.get("selftext") or item.get("content") or item.get("title") or "").strip()
        if not source_id or not text:
            continue
        signals.append({
            "source": platform,
            "source_id": source_id,
            "canonical_url": str(item.get("url") or item.get("permalink") or ""),
            "title": str(item.get("title") or text[:120]),
            "content_excerpt": text[:1000],
            "published_at": item.get("created_at") or item.get("published_at"),
            "collected_at": _now(),
        })
    return signals


def process_research_run(run_id: str) -> None:
    """Process one run without sharing the dashboard request's SQLite handle."""
    from tini.config import load_settings
    from tini.db import connect

    settings = load_settings()
    settings.ensure_home()
    conn = connect(settings.home)
    try:
        run = get_run(conn, run_id)
        if not run:
            return
        update_run(conn, run_id, "RUNNING")
        source_results: dict[str, dict[str, Any]] = {}
        signal_ids: list[str] = []
        intent_counts = {state: 0 for state in INTENT_STATES}
        for source in run.get("requested_sources") or []:
            try:
                if source == "youtube":
                    signals = (_youtube_discovery_signals(run.get("category"), run.get("region"))
                               if run.get("mode") == "discover" else _youtube_signals(run["query"]))
                elif source == "youtube_trending":
                    signals = _youtube_trending_signals(run.get("region"))
                elif source == "trends":
                    signals = _google_trends_signals(run.get("query"), run.get("region"))
                elif source in {"reddit", "facebook"}:
                    search_term = run.get("query") or run.get("category") or "emerging opportunities"
                    signals = _opencli_social_signals(source, search_term)
                elif source == "pinterest_trends":
                    raise RuntimeError("Pinterest Trends requires an authorized connector")
                elif source == "exploding_topics":
                    raise RuntimeError("Exploding Topics requires an authorized connector")
                elif source == "google_discover":
                    raise RuntimeError("Google Discover has no public research API")
                else:
                    raise RuntimeError("No connector configured for this source")
                for signal in signals:
                    signal_id, _ = add_raw_signal(conn, run_id, signal)
                    signal_ids.append(signal_id)
                    intent_counts[_research_intent(signal.get("content_excerpt", ""))] += 1
                source_results[source] = {"status": "completed", "count": len(signals)}
            except Exception as exc:
                source_results[source] = {"status": "unavailable", "count": 0, "message": str(exc)}
            update_run(conn, run_id, "RUNNING", source_results)
        if signal_ids:
            cluster_id = upsert_cluster(conn, run_id, {
                "topic": run["query"],
                "category": "Research",
                "intent_breakdown": intent_counts,
                "evidence_count": len(signal_ids),
                "confidence": min(95, 40 + len(signal_ids)),
                "confidence_rationale": f"{len(signal_ids)} matching source observations",
                "trend_state": "EMERGING",
                "trend_window": "current run",
            })
            add_opportunity(conn, cluster_id, {
                "demand_score": min(100, len(signal_ids) * 5),
                "intent_score": min(100, (intent_counts["purchase"] * 100 + intent_counts["evaluation"] * 75 + intent_counts["comparison"] * 60) / max(1, len(signal_ids))),
                "trend_score": 50,
                "monetization_score": 0,
                "opportunity_score": min(100, len(signal_ids) * 5),
                "confidence": min(95, 40 + len(signal_ids)),
                "recommended_action": "Inspect matching evidence",
                "action_rationale": "The connector returned matching observations; monetization is not verified yet.",
            })
        statuses = [result["status"] for result in source_results.values()]
        final_status = "COMPLETED" if statuses and all(status == "completed" for status in statuses) else "PARTIAL"
        if not statuses:
            final_status = "FAILED"
        update_run(conn, run_id, final_status, source_results)
    except Exception as exc:
        update_run(conn, run_id, "FAILED", error_message=str(exc))
    finally:
        with _ACTIVE_RUNS_LOCK:
            _ACTIVE_RUNS.discard(run_id)
        conn.close()


def start_research_run(run_id: str) -> None:
    with _ACTIVE_RUNS_LOCK:
        if run_id in _ACTIVE_RUNS:
            return
        _ACTIVE_RUNS.add(run_id)
    tenancy.spawn(process_research_run, run_id, name=f"signal-{run_id}")  # carries the tenant