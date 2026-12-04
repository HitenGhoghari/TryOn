"""
Usage report for Fitting Room.

Reads data/tryon.db (made by the app) and prints a summary.
It also saves 3 charts in the "reports" folder.

Run:  python report.py
Needs:  pip install -r requirements-analytics.txt
"""
import sqlite3
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw charts into files, no window needed
import matplotlib.pyplot as plt
import pandas as pd

DB_PATH = Path(__file__).parent / "data" / "tryon.db"
OUT_DIR = Path(__file__).parent / "reports"


def load() -> pd.DataFrame:
    if not DB_PATH.exists():
        sys.exit("No data yet. Run the app and make some try-ons first.")
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query("SELECT * FROM tryon_log", conn)
    if df.empty:
        sys.exit("The log is empty. Make some try-ons first.")
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    df["date"] = df["ts_utc"].dt.date
    df["hour"] = df["ts_utc"].dt.hour
    return df


def save(fig, name: str) -> None:
    OUT_DIR.mkdir(exist_ok=True)
    fig.tight_layout()
    fig.savefig(OUT_DIR / name, dpi=150)
    plt.close(fig)
    print(f"  saved reports/{name}")


def main() -> None:
    df = load()
    tries = df[df["status"].isin(["success", "error"])]   # requests that reached the model
    ok = df[df["status"] == "success"]

    print("\n=== Fitting Room report ===")
    print(f"Period: {df['ts_utc'].min():%Y-%m-%d} to {df['ts_utc'].max():%Y-%m-%d}")
    print(f"All requests: {len(df)}")
    print("\nRequests by status:")
    print(df["status"].value_counts().to_string())

    if len(tries):
        print(f"\nSuccess rate (of requests that reached the model): {len(ok) / len(tries):.0%}")
    if len(ok):
        d = ok["duration_sec"]
        print(f"Time for successful try-ons: mean {d.mean():.1f}s | median {d.median():.1f}s | "
              f"90th percentile {d.quantile(0.9):.1f}s | max {d.max():.1f}s")

    errors = df[df["status"] == "error"]
    if len(errors):
        print("\nModel errors by type:")
        print(errors["error_type"].value_counts().to_string())

    # Chart 1: requests per day, split by status
    per_day = df.groupby(["date", "status"]).size().unstack(fill_value=0)
    fig, ax = plt.subplots(figsize=(8, 4))
    per_day.plot(kind="bar", stacked=True, ax=ax)
    ax.set_title("Requests per day")
    ax.set_xlabel("Date")
    ax.set_ylabel("Requests")
    ax.legend(title="Status", bbox_to_anchor=(1.02, 1), loc="upper left")
    save(fig, "requests_per_day.png")

    # Chart 2: average wait time by hour of day (UTC)
    if len(ok):
        by_hour = ok.groupby("hour")["duration_sec"].mean()
        fig, ax = plt.subplots(figsize=(8, 4))
        by_hour.plot(kind="bar", ax=ax)
        ax.set_title("Average wait time by hour (UTC)")
        ax.set_xlabel("Hour of day (UTC)")
        ax.set_ylabel("Seconds")
        save(fig, "wait_by_hour.png")

    # Chart 3: model errors by type
    if len(errors):
        fig, ax = plt.subplots(figsize=(6, 4))
        errors["error_type"].value_counts().plot(kind="bar", ax=ax)
        ax.set_title("Model errors by type")
        ax.set_xlabel("Error type")
        ax.set_ylabel("Count")
        save(fig, "errors_by_type.png")

    print()


if __name__ == "__main__":
    main()
