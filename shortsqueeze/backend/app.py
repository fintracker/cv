"""Short Squeeze Analyzer — Flask API."""
from __future__ import annotations

import datetime as dt
import traceback
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

from analysis import enrich_short_interest, predict_next_short_interest
from finra_client import FinraClient
from price_client import get_price_history, get_ticker_info
import russell3000

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

app = Flask(__name__, static_folder=None)
CORS(app)

finra = FinraClient()


@app.route("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory(FRONTEND_DIR, filename)


@app.route("/api/universe/search")
def universe_search():
    q = request.args.get("q", "")
    return jsonify(russell3000.search(q))


@app.route("/api/universe/refresh", methods=["POST"])
def universe_refresh():
    try:
        tickers = russell3000.fetch_and_cache()
        return jsonify({"count": len(tickers)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/stock/<symbol>/info")
def stock_info(symbol):
    try:
        return jsonify(get_ticker_info(symbol))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/stock/<symbol>/analysis")
def stock_analysis(symbol):
    """Full short squeeze analysis for a symbol over a date range.

    Each data source (yfinance info/history, FINRA short interest) can fail
    independently — we return whatever succeeded and list the errors per source.
    """
    end = request.args.get("end", dt.date.today().isoformat())
    start = request.args.get(
        "start", (dt.date.today() - dt.timedelta(days=365 * 2)).isoformat()
    )

    errors = {}

    try:
        info = get_ticker_info(symbol)
    except Exception as e:
        info = {"symbol": symbol.upper()}
        errors["info"] = str(e)

    try:
        prices = get_price_history(symbol, start, end)
    except Exception as e:
        prices = []
        errors["price_history"] = str(e)

    try:
        short_records = finra.get_short_interest(symbol, start, end)
        short_dicts = [r.to_dict() for r in short_records]
    except Exception as e:
        traceback.print_exc()
        short_dicts = []
        errors["short_interest"] = str(e)

    enriched = enrich_short_interest(
        short_dicts,
        prices,
        info.get("shares_outstanding"),
        info.get("float_shares"),
    )
    prediction = predict_next_short_interest(enriched, prices)

    return jsonify(
        {
            "info": info,
            "range": {"start": start, "end": end},
            "price_history": prices,
            "short_interest": enriched,
            "prediction": prediction,
            "errors": errors,
        }
    )


@app.route("/api/debug/finra/<path>")
def finra_debug(path):
    """Probe raw FINRA dataset fields — useful for verifying field names."""
    try:
        rows = finra.probe_fields(f"/{path}", limit=2)
        return jsonify({"path": f"/{path}", "sample": rows})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/stock/<symbol>/short-volume")
def stock_short_volume(symbol):
    """Daily reported short sale volume (different from bi-monthly short interest)."""
    end = request.args.get("end", dt.date.today().isoformat())
    start = request.args.get(
        "start", (dt.date.today() - dt.timedelta(days=180)).isoformat()
    )
    try:
        return jsonify(finra.get_daily_short_volume(symbol, start, end))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
