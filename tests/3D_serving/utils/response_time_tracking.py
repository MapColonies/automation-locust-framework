"""Tracks each completed request's response time into readable latency
ranges (e.g. "200-500ms") and exposes the breakdown via a custom
/response_time_breakdown endpoint on Locust's web UI - independent from
Locust's own percentile stats, and readable at a glance as percentages
instead of raw milliseconds.
"""

from locust import events


def latency_range_labels(boundaries: list[int]) -> list[str]:
    """Turn latency boundaries like [200, 500] into readable range labels:
    ["0-200ms", "200-500ms", ">500ms"].
    """
    labels = []
    previous = 0
    for boundary in boundaries:
        labels.append(f"{previous}-{boundary}ms")
        previous = boundary
    labels.append(f">{boundaries[-1]}ms")
    return labels


def latency_range_for(response_time_ms: float, boundaries: list[int]) -> str:
    """Find which readable range label a single response time falls into."""
    previous = 0
    for boundary in boundaries:
        if response_time_ms < boundary:
            return f"{previous}-{boundary}ms"
        previous = boundary
    return f">{boundaries[-1]}ms"


def register_latency_breakdown(boundaries: list[int]) -> dict[str, int]:
    """Wire up the Locust event listeners that tally every request's
    response time into a range, and expose /response_time_breakdown on the
    web UI. Returns the live counts dict (mainly useful for inspection/tests).
    """
    response_time_counts = {label: 0 for label in latency_range_labels(boundaries)}

    @events.test_start.add_listener
    def reset_response_time_counts(environment, **kwargs):
        for label in response_time_counts:
            response_time_counts[label] = 0

    @events.request.add_listener
    def track_response_time_range(response_time, **kwargs):
        response_time_counts[latency_range_for(response_time, boundaries)] += 1

    @events.init.add_listener
    def register_response_time_breakdown_endpoint(environment, **kwargs):
        if not environment.web_ui:
            return

        @environment.web_ui.app.route("/response_time_breakdown")
        def response_time_breakdown():
            total = sum(response_time_counts.values())
            if total == 0:
                return {"total_requests": 0, "percent_by_range": {}}
            percent_by_range = {
                label: round(count / total * 100, 1) for label, count in response_time_counts.items()
            }
            return {"total_requests": total, "percent_by_range": percent_by_range}

    return response_time_counts
